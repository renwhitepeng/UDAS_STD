package org.udas

import com.fasterxml.jackson.core.JsonFactory
import com.fasterxml.jackson.core.StreamReadFeature
import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import java.nio.file.Files
import java.nio.file.Path

class ReferenceParityTest {
    private val mapper = ObjectMapper(JsonFactory.builder()
        .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION).build())

    private fun repositoryRoot(): Path {
        var current = Path.of("").toAbsolutePath().normalize()
        while (current.parent != null) {
            if (Files.exists(current.resolve("tests/vectors/basic-message.json"))) return current
            current = current.parent
        }
        throw IllegalStateException("could not locate UDAS repository root")
    }

    private fun readJson(path: String): JsonNode = mapper.readTree(repositoryRoot().resolve(path).toFile())

    private fun hex(raw: ByteArray): String = raw.joinToString("") { "%02x".format(it.toInt() and 0xFF) }

    @Test
    fun messageGoldenVectorsMatch() {
        val vectors = readJson("tests/vectors/basic-message.json").path("vectors")
        for (vector in vectors) {
            val name = vector.path("name").asText()
            val raw = vector.path("wire_hex").asText().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            if (vector.path("valid").asBoolean()) {
                assertDoesNotThrow({ ProtocolCodec.decodeMessage(raw) }, name)
            } else {
                assertThrows<ProtocolException>(name) { ProtocolCodec.decodeMessage(raw) }
            }
        }
    }

    @Test
    fun protocolInfoGoldenVectorsMatch() {
        val vectors = readJson("tests/vectors/protocol-info.json").path("vectors")
        for (vector in vectors) {
            val name = vector.path("name").asText()
            val raw = vector.path("wire_hex").asText().chunked(2).map { it.toInt(16).toByte() }.toByteArray()
            if (vector.path("valid").asBoolean()) {
                val info = assertDoesNotThrow({ ProtocolCodec.parseProtocolInfo(raw) }, name)
                assertEquals(vector.path("base_compatible").asBoolean(), info.baseCompatible, name)
            } else {
                assertThrows<ProtocolException>(name) { ProtocolCodec.parseProtocolInfo(raw) }
            }
        }
    }

    @Test
    fun schemaValueEncodingGoldenVectorsMatch() {
        val vectors = readJson("tests/vectors/value-encoding.json").path("vectors")
        for (vector in vectors) {
            val name = vector.path("name").asText()
            val schema = vector.path("schema")
            val value = vector.path("value")
            val allowJson = vector.path("allow_utf8_json").asBoolean(false)
            val encoded = assertDoesNotThrow({ ValueCodec.encodeValue(schema, value, allowJson) }, name)
            assertEquals(vector.path("wire_hex").asText(), hex(encoded), name)
            val decoded = assertDoesNotThrow({ ValueCodec.decodeValue(schema, encoded, allowJson) }, name)
            val reencoded = assertDoesNotThrow({ ValueCodec.encodeValue(schema, decoded, allowJson) }, name)
            assertArrayEquals(encoded, reencoded, name)
        }
    }

    @Test
    fun deviceModelSchemaAndReferenceModelValidate() {
        val schema = readJson("schemas/device-model.schema.json")
        val model = readJson("examples/device-model-sensor.json")
        val loaded = DeviceModel.fromJson(mapper.writeValueAsString(model), schema)
        assertTrue(loaded.capabilities.isNotEmpty())
        assertTrue(loaded.resources.isNotEmpty())
        assertEquals("property", loaded.getResource("org.udas.property.temperature").path("kind").asText())
    }

    @Test
    fun bootstrapResponseLoadsModelThroughGenericResponse() {
        val model = readJson("examples/device-model-sensor.json")
        val modelSchema = readJson("schemas/device-model.schema.json")
        val valueSchema = mapper.readTree("""{"type":"object","x-udas-wire-type":"UTF8_JSON"}""")
        val result = ValueCodec.encodeValue(valueSchema, model, allowUtf8Json = true)
        val frame = ProtocolCodec.encodeMessage(MessageType.RESPONSE, 41, listOf(
            TlvField(3, "org.udas.core.device_model".toByteArray(Charsets.UTF_8)),
            TlvField(6, byteArrayOf(ResultStatus.COMPLETED.wire.toByte())),
            TlvField(5, result)
        ))
        val loaded = DeviceModel.fromBootstrapResponse(frame, modelSchema, 41)
        assertEquals(model.path("identity").path("model_id").asText(), loaded.identity.path("model_id").asText())
    }

    @Test
    fun valueCodecRejectsReservedNestedMemberId() {
        val schema = mapper.readTree("""{
          "type":"object","x-udas-wire-type":"NESTED_TLV","properties":{
            "bad":{"type":"boolean","x-udas-wire-type":"U8","x-udas-false":0,"x-udas-true":1,"x-udas-member-id":32767}
          }
        }""")
        assertThrows<ProtocolException> { ValueCodec.validateWireSchema(schema) }
    }
}
