package org.udas

import com.fasterxml.jackson.core.JsonFactory
import com.fasterxml.jackson.core.StreamReadFeature
import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import java.nio.ByteBuffer
import java.nio.ByteOrder

class DeviceModel private constructor(val document: JsonNode) {
    val modelVersion: String = document.path("model_version").asText()
    val identity: JsonNode = document.path("identity")
    val capabilities: Map<String, JsonNode> = document.path("capabilities").associateBy { it.path("capability_id").asText() }
    val resources: Map<String, JsonNode> = document.path("resources").associateBy { it.path("resource_id").asText() }

    fun getResource(resourceId: String, expectedKind: String? = null): JsonNode {
        val resource = resources[resourceId] ?: throw ProtocolException("unknown resource_id '$resourceId'")
        if (expectedKind != null && resource.path("kind").asText() != expectedKind) {
            throw ProtocolException("resource '$resourceId' is ${resource.path("kind").asText()}, expected $expectedKind")
        }
        return resource
    }

    fun capabilitiesForResource(resourceId: String): List<JsonNode> {
        val resource = getResource(resourceId)
        return resource.path("capability_refs").map { capabilities.getValue(it.asText()) }
    }

    companion object {
        private val mapper = ObjectMapper(JsonFactory.builder()
            .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION).build())
        private val schemaNames = listOf("value_schema", "input_schema", "result_schema", "progress_schema", "payload_schema")

        fun fromJson(document: ByteArray, modelSchema: JsonNode): DeviceModel {
            if (document.size >= 3 && document[0] == 0xEF.toByte() && document[1] == 0xBB.toByte() && document[2] == 0xBF.toByte()) {
                throw ProtocolException("Device Model JSON must not contain a UTF-8 BOM")
            }
            val text = try {
                Charsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(document)).toString()
            } catch (ex: Exception) {
                throw ProtocolException("Device Model must be strict UTF-8", ex)
            }
            return fromJson(text, modelSchema)
        }

        fun fromJson(document: String, modelSchema: JsonNode): DeviceModel {
            val model = try { mapper.readTree(document) } catch (ex: Exception) {
                throw ProtocolException("invalid Device Model JSON", ex)
            }
            if (model == null || !model.isObject) throw ProtocolException("Device Model root must be an object")
            validateJson(modelSchema, model)
            val capabilities = model.path("capabilities")
            val capabilityIds = capabilities.map { it.path("capability_id").asText() }
            if (capabilityIds.size != capabilityIds.toSet().size) throw ProtocolException("duplicate capability_id in Device Model")
            val resourceNodes = model.path("resources")
            val resourceIds = resourceNodes.map { it.path("resource_id").asText() }
            if (resourceIds.size != resourceIds.toSet().size) throw ProtocolException("duplicate resource_id in Device Model")
            val knownCapabilities = capabilityIds.toSet()
            for ((index, resource) in resourceNodes.withIndex()) {
                for (reference in resource.path("capability_refs")) {
                    if (reference.asText() !in knownCapabilities) {
                        throw ProtocolException("resource ${resource.path("resource_id").asText()} references unknown capability ${reference.asText()}")
                    }
                }
                for (schemaName in schemaNames) {
                    if (resource.has(schemaName)) ValueCodec.validateWireSchema(resource[schemaName], "resources[$index].$schemaName")
                }
            }
            return DeviceModel(model)
        }

        fun fromBootstrapResponse(
            frame: ByteArray,
            modelSchema: JsonNode,
            transactionId: Long,
            maxDocumentOctets: Int = 4000,
            maxLogicalMessage: Int = 4096
        ): DeviceModel {
            if (frame.size > maxLogicalMessage) throw ProtocolException("bootstrap RESPONSE exceeds max_logical_message")
            val message = ProtocolCodec.decodeMessage(frame)
            if (message.messageType != MessageType.RESPONSE) throw ProtocolException("device-model bootstrap must be a RESPONSE")
            if (message.transactionId != transactionId) throw ProtocolException("bootstrap RESPONSE Transaction ID mismatch")
            if (message.fields[6]?.value?.firstOrNull()?.toInt()?.and(0xFF) != ResultStatus.COMPLETED.wire) {
                throw ProtocolException("device-model bootstrap did not complete successfully")
            }
            message.fields[3]?.let {
                val id = it.value.toString(Charsets.UTF_8)
                if (id != "org.udas.core.device_model") throw ProtocolException("bootstrap RESPONSE RESOURCE_ID mismatch")
            }
            val result = message.fields[5]?.value ?: throw ProtocolException("device-model bootstrap RESPONSE requires RESULT")
            if (result.size < 4) throw ProtocolException("bootstrap UTF8_JSON root wrapper is missing")
            val length = ByteBuffer.wrap(result, 2, 2).order(ByteOrder.LITTLE_ENDIAN).short.toInt() and 0xFFFF
            if (length > maxDocumentOctets) throw ProtocolException("Device Model JSON exceeds max_document_octets")
            val schema = mapper.readTree("""{"type":"object","x-udas-wire-type":"UTF8_JSON"}""")
            val document = ValueCodec.decodeValue(schema, result, allowUtf8Json = true)
            return fromJson(mapper.writeValueAsString(document), modelSchema)
        }

        private fun validateJson(schema: JsonNode, value: JsonNode) {
            val validator = com.networknt.schema.JsonSchemaFactory
                .getInstance(com.networknt.schema.SpecVersion.VersionFlag.V202012).getSchema(schema)
            val errors = validator.validate(value)
            if (errors.isNotEmpty()) throw ProtocolException("Device Model does not satisfy its Schema: ${errors.first().message}")
        }
    }
}
