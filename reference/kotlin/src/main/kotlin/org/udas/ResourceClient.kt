package org.udas

import com.fasterxml.jackson.databind.JsonNode
import java.nio.ByteBuffer
import java.nio.ByteOrder

data class RemoteError(val domain: Int, val code: Int, val detail: String = "")
data class ResourceResponse(
    val transactionId: Long,
    val status: ResultStatus,
    val result: JsonNode? = null,
    val error: RemoteError? = null,
    val operationInstanceId: ByteArray? = null,
    val stateVersion: Long? = null
)
data class ResourceEvent(
    val resourceId: String,
    val payload: JsonNode,
    val eventId: String? = null,
    val epoch: Long? = null,
    val sequence: Long? = null,
    val timestampUtcMs: Long? = null,
    val operationInstanceId: ByteArray? = null,
    val stateVersion: Long? = null
)

object FieldIds {
    const val CONTROL_OPCODE = 1
    const val RESOURCE_KIND = 2
    const val RESOURCE_ID = 3
    const val ARGUMENTS = 4
    const val RESULT = 5
    const val RESULT_STATUS = 6
    const val ERROR_DOMAIN = 7
    const val ERROR_CODE = 8
    const val REQUEST_TOKEN = 9
    const val OPERATION_INSTANCE_ID = 10
    const val EVENT_ID = 11
    const val EVENT_EPOCH = 12
    const val EVENT_SEQUENCE = 13
    const val TIMESTAMP_UTC_MS = 14
    const val STATE_VERSION = 15
    const val DETAIL = 24
    const val EVENT_PAYLOAD = 25
}

class ResourceClient(private val model: DeviceModel) {
    private fun requestFields(
        kind: ResourceKind,
        resourceId: String,
        arguments: ByteArray? = null,
        requestToken: ByteArray? = null
    ): List<TlvField> {
        val fields = mutableListOf(
            TlvField(FieldIds.RESOURCE_KIND, byteArrayOf(kind.wire.toByte())),
            TlvField(FieldIds.RESOURCE_ID, resourceId.toByteArray(Charsets.UTF_8))
        )
        if (arguments != null) fields += TlvField(FieldIds.ARGUMENTS, arguments)
        if (requestToken != null) {
            if (requestToken.size != 16) throw ProtocolException("REQUEST_TOKEN must be exactly 16 octets")
            fields += TlvField(FieldIds.REQUEST_TOKEN, requestToken)
        }
        return fields
    }

    fun buildPropertyRead(resourceId: String, transactionId: Long): ByteArray {
        val resource = model.getResource(resourceId, "property")
        if (!resource.path("readable").asBoolean(false)) throw ProtocolException("Property '$resourceId' is not readable")
        return ProtocolCodec.encodeMessage(MessageType.REQUEST, transactionId, requestFields(ResourceKind.PROPERTY, resourceId))
    }

    fun buildPropertyWrite(
        resourceId: String,
        value: JsonNode,
        transactionId: Long,
        expectedStateVersion: Long? = null
    ): ByteArray {
        val resource = model.getResource(resourceId, "property")
        if (!resource.path("writable").asBoolean(false)) throw ProtocolException("Property '$resourceId' is not writable")
        val arguments = ValueCodec.encodeValue(resource["value_schema"], value)
        val fields = requestFields(ResourceKind.PROPERTY, resourceId, arguments).toMutableList()
        if (expectedStateVersion != null) {
            if (!resource.path("state_versioned").asBoolean(false)) throw ProtocolException("expectedStateVersion requires a state_versioned Property")
            if (expectedStateVersion !in 0..0xFFFF_FFFFL) throw ProtocolException("expectedStateVersion must fit U32")
            fields += TlvField(FieldIds.STATE_VERSION, ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN).putInt(expectedStateVersion.toInt()).array())
        }
        return ProtocolCodec.encodeMessage(MessageType.REQUEST, transactionId, fields)
    }

    fun buildOperationInvoke(
        resourceId: String,
        arguments: JsonNode,
        transactionId: Long,
        requestToken: ByteArray? = null
    ): ByteArray {
        val resource = model.getResource(resourceId, "operation")
        val tokenRequired = resource.path("request_token_required").asBoolean(false)
        if (tokenRequired && requestToken == null) throw ProtocolException("this Operation requires a REQUEST_TOKEN")
        if (!tokenRequired && requestToken != null) throw ProtocolException("REQUEST_TOKEN is valid only when declared by the Operation")
        val encoded = ValueCodec.encodeValue(resource["input_schema"], arguments)
        return ProtocolCodec.encodeMessage(
            MessageType.REQUEST, transactionId,
            requestFields(ResourceKind.OPERATION, resourceId, encoded, requestToken)
        )
    }

    fun decodeResponse(frame: ByteArray, resourceId: String, transactionId: Long, action: String): ResourceResponse {
        val message = ProtocolCodec.decodeMessage(frame)
        if (message.messageType != MessageType.RESPONSE) throw ProtocolException("expected RESPONSE")
        if (message.transactionId != transactionId) throw ProtocolException("RESPONSE Transaction ID does not match request")
        val resource = model.getResource(resourceId)
        message.fields[FieldIds.RESOURCE_ID]?.let {
            if (it.value.toString(Charsets.UTF_8) != resourceId) throw ProtocolException("RESPONSE RESOURCE_ID does not match request")
        }
        val statusValue = message.fields[FieldIds.RESULT_STATUS]?.value?.firstOrNull()?.toInt()?.and(0xFF)
            ?: throw ProtocolException("RESPONSE requires RESULT_STATUS")
        val status = ResultStatus.entries.firstOrNull { it.wire == statusValue }
            ?: throw ProtocolException("unknown RESULT_STATUS")

        if (status == ResultStatus.RECEIVED) return ResourceResponse(transactionId, status)
        if (status == ResultStatus.FAILED || status == ResultStatus.UNKNOWN) {
            val domain = message.fields[FieldIds.ERROR_DOMAIN]?.value?.firstOrNull()?.toInt()?.and(0xFF)
                ?: throw ProtocolException("FAILED/UNKNOWN requires ERROR_DOMAIN")
            val codeBytes = message.fields[FieldIds.ERROR_CODE]?.value ?: throw ProtocolException("FAILED/UNKNOWN requires ERROR_CODE")
            val code = ByteBuffer.wrap(codeBytes).order(ByteOrder.LITTLE_ENDIAN).short.toInt() and 0xFFFF
            val detail = message.fields[FieldIds.DETAIL]?.value?.toString(Charsets.UTF_8) ?: ""
            return ResourceResponse(transactionId, status, error = RemoteError(domain, code, detail))
        }

        return when (resource.path("kind").asText()) {
            "property" -> {
                if (action != "read" && action != "write") throw ProtocolException("Property response action must be read or write")
                if (status != ResultStatus.COMPLETED) throw ProtocolException("Property Read/Write must complete synchronously")
                val resultField = message.fields[FieldIds.RESULT]
                if (action == "read" && resultField == null) throw ProtocolException("successful Property Read requires RESULT")
                val result = resultField?.let { ValueCodec.decodeValue(resource["value_schema"], it.value) }
                val stateVersion = message.fields[FieldIds.STATE_VERSION]
                val versioned = resource.path("state_versioned").asBoolean(false)
                if (versioned && stateVersion == null) throw ProtocolException("state_versioned Property response requires STATE_VERSION")
                if (!versioned && stateVersion != null) throw ProtocolException("STATE_VERSION is not valid for a non-versioned Property")
                ResourceResponse(transactionId, status, result = result, stateVersion = stateVersion?.let { readU32(it.value) })
            }
            "operation" -> {
                if (action != "invoke") throw ProtocolException("Operation response action must be invoke")
                if (FieldIds.STATE_VERSION in message.fields) throw ProtocolException("STATE_VERSION is only defined for state_versioned Property resources")
                val execution = resource.path("execution").asText()
                val instance = message.fields[FieldIds.OPERATION_INSTANCE_ID]?.value
                if (instance != null && execution != "asynchronous") throw ProtocolException("synchronous Operation must not return OPERATION_INSTANCE_ID")
                val result = when {
                    status == ResultStatus.COMPLETED -> {
                        val field = message.fields[FieldIds.RESULT] ?: throw ProtocolException("completed Operation requires RESULT")
                        ValueCodec.decodeValue(resource["result_schema"], field.value)
                    }
                    status == ResultStatus.ACCEPTED && execution == "asynchronous" -> null
                    else -> throw ProtocolException("invalid status for Operation execution mode")
                }
                ResourceResponse(transactionId, status, result = result, operationInstanceId = instance?.copyOf())
            }
            else -> throw ProtocolException("RESPONSE cannot be correlated to an Event resource")
        }
    }

    fun decodeEvent(frame: ByteArray): ResourceEvent {
        val message = ProtocolCodec.decodeMessage(frame)
        if (message.messageType != MessageType.EVENT) throw ProtocolException("expected EVENT")
        val resourceId = message.fields[FieldIds.RESOURCE_ID]?.value?.toString(Charsets.UTF_8)
            ?: throw ProtocolException("EVENT requires RESOURCE_ID")
        val resource = model.getResource(resourceId, "event")
        val payloadField = message.fields[FieldIds.EVENT_PAYLOAD] ?: throw ProtocolException("EVENT requires EVENT_PAYLOAD")
        val reliability = resource.path("reliability").asText("best_effort")
        val epoch = message.fields[FieldIds.EVENT_EPOCH]?.let { readU32(it.value) }
        val sequence = message.fields[FieldIds.EVENT_SEQUENCE]?.let { readU32(it.value) }
        if (reliability == "sequenced" || reliability == "replayable") {
            if (sequence == null) throw ProtocolException("sequenced/replayable Event requires EVENT_SEQUENCE")
        }
        if (reliability == "best_effort" && (epoch != null || sequence != null)) {
            throw ProtocolException("BEST_EFFORT Event must not carry EVENT_EPOCH or EVENT_SEQUENCE")
        }
        return ResourceEvent(
            resourceId = resourceId,
            payload = ValueCodec.decodeValue(resource["payload_schema"], payloadField.value),
            eventId = message.fields[FieldIds.EVENT_ID]?.value?.toString(Charsets.UTF_8),
            epoch = epoch,
            sequence = sequence,
            timestampUtcMs = message.fields[FieldIds.TIMESTAMP_UTC_MS]?.let { readU64(it.value) },
            operationInstanceId = message.fields[FieldIds.OPERATION_INSTANCE_ID]?.value?.copyOf(),
            stateVersion = message.fields[FieldIds.STATE_VERSION]?.let { readU32(it.value) }
        )
    }

    companion object {
        fun buildModelRead(transactionId: Long): ByteArray = ProtocolCodec.encodeMessage(
            MessageType.REQUEST, transactionId,
            listOf(
                TlvField(FieldIds.RESOURCE_KIND, byteArrayOf(ResourceKind.PROPERTY.wire.toByte())),
                TlvField(FieldIds.RESOURCE_ID, "org.udas.core.device_model".toByteArray(Charsets.UTF_8))
            )
        )

        private fun readU32(raw: ByteArray): Long {
            if (raw.size != 4) throw ProtocolException("U32 field must be 4 octets")
            return ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN).int.toLong() and 0xFFFF_FFFFL
        }

        private fun readU64(raw: ByteArray): Long {
            if (raw.size != 8) throw ProtocolException("U64 field must be 8 octets")
            return ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN).long
        }
    }
}
