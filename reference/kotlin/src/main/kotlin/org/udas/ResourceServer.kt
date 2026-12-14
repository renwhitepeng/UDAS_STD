package org.udas

import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import java.nio.ByteBuffer
import java.nio.ByteOrder

data class SecurityContext(
    val linkEncrypted: Boolean = false,
    val linkAuthenticated: Boolean = false,
    val bonded: Boolean = false,
    val principalId: String? = null,
    val roles: Set<String> = emptySet()
)

class RemoteFailure(val domain: Int, val code: Int, val detail: String = "") : RuntimeException(detail)

class ResourceSecurityPolicy(
    private val vendorAuthorizer: ((JsonNode, String, SecurityContext) -> Boolean)? = null
) {
    fun authorize(resource: JsonNode, action: String, context: SecurityContext) {
        val security = resource.path("security")
        if (!security.isObject) throw RemoteFailure(0x04, 0x0403, "resource security declaration is unavailable")
        if (security.path("link_encryption").asText() !in setOf("required", "not_required") ||
            security.path("link_authentication").asText() !in setOf("required", "not_required") ||
            security.path("bonding").asText() !in setOf("required", "optional", "not_required")) {
            throw RemoteFailure(0x04, 0x0403, "invalid resource security declaration")
        }
        if (security.path("link_encryption").asText() == "required" && !context.linkEncrypted) {
            throw RemoteFailure(0x04, 0x0401, "ENCRYPTION_REQUIRED")
        }
        if (security.path("link_authentication").asText() == "required" && !context.linkAuthenticated) {
            throw RemoteFailure(0x04, 0x0402, "AUTHENTICATION_REQUIRED")
        }
        if (security.path("bonding").asText() == "required" && !context.bonded) {
            throw RemoteFailure(0x04, 0x0406, "BONDING_REQUIRED")
        }
        when (security.path("application_authorization").asText()) {
            "public" -> Unit
            "authenticated_principal" -> if (context.principalId.isNullOrBlank()) {
                throw RemoteFailure(0x04, 0x0403, "AUTHORIZATION_DENIED")
            }
            "owner" -> if (context.principalId.isNullOrBlank() || "owner" !in context.roles) {
                throw RemoteFailure(0x04, 0x0403, "AUTHORIZATION_DENIED")
            }
            "administrator" -> if (context.principalId.isNullOrBlank() || "administrator" !in context.roles) {
                throw RemoteFailure(0x04, 0x0403, "AUTHORIZATION_DENIED")
            }
            "vendor_defined" -> {
                val allowed = try { vendorAuthorizer?.invoke(resource, action, context) == true } catch (_: Exception) { false }
                if (!allowed) throw RemoteFailure(0x04, 0x0403, "AUTHORIZATION_DENIED")
            }
            else -> throw RemoteFailure(0x04, 0x0403, "unsupported application authorization policy")
        }
    }
}

data class PropertyBinding(
    val read: (() -> Any?)? = null,
    val write: ((JsonNode, Long?) -> Any?)? = null
)
data class PropertyReadResult(val value: JsonNode, val stateVersion: Long? = null)
data class PropertyWriteResult(val value: JsonNode? = null, val stateVersion: Long? = null)
data class OperationAccepted(val instanceId: ByteArray? = null)

class ResourceServer(
    private val model: DeviceModel,
    private val properties: Map<String, PropertyBinding> = emptyMap(),
    private val operations: Map<String, (JsonNode, ByteArray?) -> Any?> = emptyMap(),
    private val maxDocumentOctets: Int = 4000,
    internal val maxLogicalMessage: Int = 4096,
    private val securityContextProvider: (() -> SecurityContext)? = null,
    private val securityPolicy: ResourceSecurityPolicy = ResourceSecurityPolicy(),
    private val bootstrapAuthorizer: ((SecurityContext) -> Boolean)? = null
) {
    private val mapper = ObjectMapper()
    private val bootstrapId = "org.udas.core.device_model"
    private val bootstrapSchema = mapper.readTree("""{"type":"object","x-udas-wire-type":"UTF8_JSON"}""")

    private fun securityContext(): SecurityContext {
        if (securityContextProvider == null) return SecurityContext()
        return try {
            securityContextProvider.invoke()
        } catch (ex: Exception) {
            throw RemoteFailure(0x04, 0x0403, "trusted security context provider failed")
        }
    }

    private fun authorize(resource: JsonNode, action: String) {
        try {
            securityPolicy.authorize(resource, action, securityContext())
        } catch (error: RemoteFailure) {
            throw error
        } catch (_: Exception) {
            throw RemoteFailure(0x04, 0x0403, "security policy evaluation failed")
        }
    }

    private fun authorizeBootstrap() {
        if (securityContextProvider == null || bootstrapAuthorizer == null) {
            throw RemoteFailure(0x04, 0x0403, "bootstrap security policy or trusted context is not configured")
        }
        val allowed = try { bootstrapAuthorizer.invoke(securityContext()) } catch (_: Exception) { false }
        if (!allowed) throw RemoteFailure(0x04, 0x0403, "bootstrap access denied")
    }

    fun handleRequest(frame: ByteArray): ByteArray {
        val message = ProtocolCodec.decodeMessage(frame)
        if (message.messageType != MessageType.REQUEST) throw ProtocolException("ResourceServer accepts REQUEST messages only")
        val transactionId = message.transactionId
        val resourceId = message.fields[FieldIds.RESOURCE_ID]?.value?.toString(Charsets.UTF_8)
            ?: throw ProtocolException("REQUEST requires RESOURCE_ID")
        val kindValue = message.fields[FieldIds.RESOURCE_KIND]?.value?.firstOrNull()?.toInt()?.and(0xFF)
            ?: throw ProtocolException("REQUEST requires RESOURCE_KIND")
        val kind = ResourceKind.entries.firstOrNull { it.wire == kindValue }
            ?: return errorResponse(transactionId, resourceId, RemoteFailure(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED"))
        if (frame.size > maxLogicalMessage) return errorResponse(transactionId, resourceId, RemoteFailure(0x01, 0x0106, "MESSAGE_TOO_LARGE"))

        if (resourceId == bootstrapId) {
            return try {
                authorizeBootstrap()
                if (kind != ResourceKind.PROPERTY || FieldIds.ARGUMENTS in message.fields ||
                    FieldIds.STATE_VERSION in message.fields || FieldIds.REQUEST_TOKEN in message.fields) {
                    throw RemoteFailure(0x03, 0x0303, "invalid bootstrap Property request")
                }
                val documentBytes = mapper.writeValueAsBytes(model.document)
                if (documentBytes.size > maxDocumentOctets) throw RemoteFailure(0x01, 0x0106, "MESSAGE_TOO_LARGE")
                val result = ValueCodec.encodeValue(bootstrapSchema, model.document, allowUtf8Json = true)
                successResponse(transactionId, resourceId, listOf(
                    TlvField(FieldIds.RESOURCE_ID, resourceId.toByteArray(Charsets.UTF_8)),
                    TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.COMPLETED.wire.toByte())),
                    TlvField(FieldIds.RESULT, result)
                ))
            } catch (error: RemoteFailure) {
                errorResponse(transactionId, resourceId, error)
            } catch (error: Exception) {
                errorResponse(transactionId, resourceId, RemoteFailure(0x05, 0x0501, "device model serialization failed"))
            }
        }

        val resource = try { model.getResource(resourceId) } catch (_: ProtocolException) {
            return errorResponse(transactionId, resourceId, RemoteFailure(0x03, 0x0301, "RESOURCE_NOT_FOUND"))
        }
        return try {
            when (kind) {
                ResourceKind.PROPERTY -> {
                    if (resource.path("kind").asText() != "property") throw RemoteFailure(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED")
                    authorize(resource, if (FieldIds.ARGUMENTS in message.fields) "write" else "read")
                    handleProperty(message, resource)
                }
                ResourceKind.OPERATION -> {
                    if (resource.path("kind").asText() != "operation") throw RemoteFailure(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED")
                    authorize(resource, "invoke")
                    handleOperation(message, resource)
                }
                else -> throw RemoteFailure(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED")
            }
        } catch (error: RemoteFailure) {
            errorResponse(transactionId, resourceId, error)
        } catch (error: ProtocolException) {
            errorResponse(transactionId, resourceId, RemoteFailure(0x03, 0x0303, error.message ?: "invalid request"))
        } catch (error: Exception) {
            errorResponse(transactionId, resourceId, RemoteFailure(0x05, 0x0501, "device handler failed"))
        }
    }

    private fun handleProperty(message: UdasMessage, resource: JsonNode): ByteArray {
        val id = resource.path("resource_id").asText()
        if (FieldIds.REQUEST_TOKEN in message.fields) throw RemoteFailure(0x03, 0x0303, "REQUEST_TOKEN is only valid for Operations")
        val write = FieldIds.ARGUMENTS in message.fields
        if (!write && FieldIds.STATE_VERSION in message.fields) throw RemoteFailure(0x03, 0x0303, "STATE_VERSION is only valid for Property Write")
        val binding = properties[id] ?: throw RemoteFailure(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED")
        val versioned = resource.path("state_versioned").asBoolean(false)
        if (write) {
            if (!resource.path("writable").asBoolean(false) || binding.write == null) throw RemoteFailure(0x03, 0x0302, "Property is not writable")
            val expected = message.fields[FieldIds.STATE_VERSION]?.let { readU32(it.value) }
            if (expected != null && !versioned) throw RemoteFailure(0x03, 0x0303, "STATE_VERSION is not valid for this Property")
            val value = ValueCodec.decodeValue(resource["value_schema"], message.fields.getValue(FieldIds.ARGUMENTS).value)
            val result = binding.write.invoke(value, expected)
            val writeResult = result as? PropertyWriteResult
            val resultValue = if (writeResult != null) writeResult.value else result?.let { toJsonNode(it) }
            val version = writeResult?.stateVersion
            if (versioned && version == null) throw RemoteFailure(0x05, 0x0501, "versioned write handler must return an atomic state version")
            if (!versioned && version != null) throw RemoteFailure(0x05, 0x0501, "non-versioned Property handler returned STATE_VERSION")
            val fields = mutableListOf(
                TlvField(FieldIds.RESOURCE_ID, id.toByteArray(Charsets.UTF_8)),
                TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.COMPLETED.wire.toByte()))
            )
            if (resultValue != null) fields += TlvField(FieldIds.RESULT, encodeServerValue(resource["value_schema"], resultValue))
            if (version != null) fields += TlvField(FieldIds.STATE_VERSION, u32(version, "STATE_VERSION"))
            return successResponse(message.transactionId, id, fields)
        }
        if (!resource.path("readable").asBoolean(false) || binding.read == null) throw RemoteFailure(0x03, 0x0302, "Property is not readable")
        val result = binding.read.invoke()
        val readResult = result as? PropertyReadResult
        val value = readResult?.value ?: result?.let { toJsonNode(it) } ?: throw RemoteFailure(0x05, 0x0501, "Property read handler returned no value")
        val version = readResult?.stateVersion
        if (versioned && version == null) throw RemoteFailure(0x05, 0x0501, "versioned read handler must return an atomic value/state-version snapshot")
        if (!versioned && version != null) throw RemoteFailure(0x05, 0x0501, "non-versioned Property handler returned STATE_VERSION")
        val fields = mutableListOf(
            TlvField(FieldIds.RESOURCE_ID, id.toByteArray(Charsets.UTF_8)),
            TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.COMPLETED.wire.toByte())),
            TlvField(FieldIds.RESULT, encodeServerValue(resource["value_schema"], value))
        )
        if (version != null) fields += TlvField(FieldIds.STATE_VERSION, u32(version, "STATE_VERSION"))
        return successResponse(message.transactionId, id, fields)
    }

    private fun handleOperation(message: UdasMessage, resource: JsonNode): ByteArray {
        val id = resource.path("resource_id").asText()
        val handler = operations[id] ?: throw RemoteFailure(0x03, 0x0302, "RESOURCE_NOT_SUPPORTED")
        val tokenRequired = resource.path("request_token_required").asBoolean(false)
        val token = message.fields[FieldIds.REQUEST_TOKEN]?.value
        if (tokenRequired && token == null) throw RemoteFailure(0x03, 0x0303, "REQUEST_TOKEN required")
        if (!tokenRequired && token != null) throw RemoteFailure(0x03, 0x0303, "REQUEST_TOKEN is not declared for this Operation")
        if (FieldIds.STATE_VERSION in message.fields) throw RemoteFailure(0x03, 0x0303, "STATE_VERSION is only valid for state_versioned Property writes")
        val arguments = ValueCodec.decodeValue(resource["input_schema"], message.fields.getValue(FieldIds.ARGUMENTS).value)
        val result = handler.invoke(arguments, token?.copyOf())
        val fields = mutableListOf(TlvField(FieldIds.RESOURCE_ID, id.toByteArray(Charsets.UTF_8)))
        if (result is OperationAccepted) {
            if (resource.path("execution").asText() != "asynchronous") throw RemoteFailure(0x05, 0x0501, "synchronous Operation cannot return ACCEPTED")
            fields += TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.ACCEPTED.wire.toByte()))
            result.instanceId?.let {
                if (it.size != 16) throw RemoteFailure(0x03, 0x0303, "OPERATION_INSTANCE_ID must be 16 octets")
                fields += TlvField(FieldIds.OPERATION_INSTANCE_ID, it.copyOf())
            }
        } else {
            fields += TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.COMPLETED.wire.toByte()))
            fields += TlvField(FieldIds.RESULT, encodeServerValue(resource["result_schema"], toJsonNode(result)))
        }
        return successResponse(message.transactionId, id, fields)
    }

    fun emitEvent(
        resourceId: String,
        payload: JsonNode,
        eventId: String? = null,
        epoch: Long? = null,
        sequence: Long? = null,
        timestampUtcMs: Long? = null,
        stateVersion: Long? = null,
        operationInstanceId: ByteArray? = null
    ): ByteArray {
        val resource = model.getResource(resourceId, "event")
        val reliability = resource.path("reliability").asText("best_effort")
        if ((reliability == "sequenced" || reliability == "replayable") && sequence == null) {
            throw ProtocolException("sequenced/replayable Event requires EVENT_SEQUENCE")
        }
        if (reliability == "best_effort" && (epoch != null || sequence != null)) {
            throw ProtocolException("BEST_EFFORT Event must not carry EVENT_EPOCH or EVENT_SEQUENCE")
        }
        authorize(resource, "event_delivery")
        val fields = mutableListOf(
            TlvField(FieldIds.RESOURCE_ID, resourceId.toByteArray(Charsets.UTF_8)),
            TlvField(FieldIds.EVENT_PAYLOAD, ValueCodec.encodeValue(resource["payload_schema"], payload))
        )
        if (operationInstanceId != null) {
            if (operationInstanceId.size != 16) throw ProtocolException("OPERATION_INSTANCE_ID must be 16 octets")
            fields += TlvField(FieldIds.OPERATION_INSTANCE_ID, operationInstanceId.copyOf())
        }
        if (eventId != null) fields += TlvField(FieldIds.EVENT_ID, eventId.toByteArray(Charsets.UTF_8))
        if (epoch != null) fields += TlvField(FieldIds.EVENT_EPOCH, u32(epoch, "EVENT_EPOCH"))
        if (sequence != null) fields += TlvField(FieldIds.EVENT_SEQUENCE, u32(sequence, "EVENT_SEQUENCE"))
        if (timestampUtcMs != null) fields += TlvField(FieldIds.TIMESTAMP_UTC_MS, u64(timestampUtcMs, "TIMESTAMP_UTC_MS"))
        if (stateVersion != null) fields += TlvField(FieldIds.STATE_VERSION, u32(stateVersion, "STATE_VERSION"))
        val frame = ProtocolCodec.encodeMessage(MessageType.EVENT, 0, fields)
        if (frame.size > maxLogicalMessage) throw ProtocolException("EVENT exceeds max_logical_message")
        return frame
    }

    private fun successResponse(transactionId: Long, resourceId: String, fields: List<TlvField>): ByteArray {
        val frame = ProtocolCodec.encodeMessage(MessageType.RESPONSE, transactionId, fields)
        if (frame.size > maxLogicalMessage) return errorResponse(transactionId, resourceId, RemoteFailure(0x01, 0x0106, "MESSAGE_TOO_LARGE"))
        return frame
    }

    private fun errorResponse(transactionId: Long, resourceId: String, error: RemoteFailure): ByteArray {
        val fields = mutableListOf(
            TlvField(FieldIds.RESOURCE_ID, resourceId.toByteArray(Charsets.UTF_8)),
            TlvField(FieldIds.RESULT_STATUS, byteArrayOf(ResultStatus.FAILED.wire.toByte())),
            TlvField(FieldIds.ERROR_DOMAIN, byteArrayOf(error.domain.toByte())),
            TlvField(FieldIds.ERROR_CODE, ByteBuffer.allocate(2).order(ByteOrder.LITTLE_ENDIAN).putShort(error.code.toShort()).array())
        )
        if (error.detail.isNotEmpty()) fields += TlvField(FieldIds.DETAIL, error.detail.toByteArray(Charsets.UTF_8))
        return ProtocolCodec.encodeMessage(MessageType.RESPONSE, transactionId, fields)
    }

    private fun encodeServerValue(schema: JsonNode, value: JsonNode): ByteArray = try {
        ValueCodec.encodeValue(schema, value)
    } catch (error: Exception) {
        throw RemoteFailure(0x05, 0x0501, "device handler returned a value outside its Schema")
    }

    private fun toJsonNode(value: Any?): JsonNode = when (value) {
        is JsonNode -> value
        else -> mapper.valueToTree(value)
    }

    private fun readU32(raw: ByteArray): Long {
        if (raw.size != 4) throw ProtocolException("STATE_VERSION must be U32")
        return ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN).int.toLong() and 0xFFFF_FFFFL
    }

    private fun u32(value: Long, label: String): ByteArray {
        if (value !in 0..0xFFFF_FFFFL) throw ProtocolException("$label must fit U32")
        return ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN).putInt(value.toInt()).array()
    }

    private fun u64(value: Long, label: String): ByteArray {
        if (value < 0) throw ProtocolException("$label must be non-negative in this SDK API")
        return ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putLong(value).array()
    }
}
