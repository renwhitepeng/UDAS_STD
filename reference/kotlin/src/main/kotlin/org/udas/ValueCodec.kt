package org.udas

import com.fasterxml.jackson.core.JsonFactory
import com.fasterxml.jackson.core.StreamReadFeature
import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import com.networknt.schema.JsonSchemaFactory
import com.networknt.schema.SpecVersion
import java.math.BigDecimal
import java.math.BigInteger
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.charset.CodingErrorAction
import java.util.Base64

object ValueCodec {
    private val mapper = ObjectMapper(JsonFactory.builder()
        .enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION).build())
    private val unsigned = setOf("U8", "U16", "U32", "U64")
    private val signed = setOf("I8", "I16", "I32", "I64")
    private val floats = setOf("F32", "F64")
    private val numeric = unsigned + signed + floats
    private val supported = numeric + setOf("UTF8", "BYTES", "NESTED_TLV", "ARRAY", "UTF8_JSON")

    fun validateWireSchema(schema: JsonNode, path: String = "$", allowUtf8Json: Boolean = false) {
        if (!schema.isObject) throw ProtocolException("$path: Schema must be an object")
        val type = schema.path("type").asText("")
        val wire = schema.path("x-udas-wire-type").asText("")
        if (wire !in supported) throw ProtocolException("$path: missing or unsupported x-udas-wire-type")
        when (type) {
            "object" -> {
                if (wire == "UTF8_JSON") {
                    if (!allowUtf8Json) throw ProtocolException("$path: UTF8_JSON is reserved for the core bootstrap Property")
                    return
                }
                if (wire != "NESTED_TLV") throw ProtocolException("$path: object requires NESTED_TLV")
                val properties = schema.path("properties")
                val ids = mutableSetOf<Int>()
                if (properties.isObject) {
                    val it = properties.fields()
                    while (it.hasNext()) {
                        val entry = it.next()
                        val child = entry.value
                        val id = child.path("x-udas-member-id")
                        if (!id.isIntegralNumber || id.intValue() !in 1..0x7FFE) {
                            throw ProtocolException("$path.properties.${entry.key}: x-udas-member-id must be in 1..0x7FFE")
                        }
                        if (!ids.add(id.intValue())) throw ProtocolException("$path.properties.${entry.key}: duplicate member ID")
                        if (child.has("x-udas-critical") && !child["x-udas-critical"].isBoolean) {
                            throw ProtocolException("$path.properties.${entry.key}: x-udas-critical must be boolean")
                        }
                        validateWireSchema(child, "$path.properties.${entry.key}", allowUtf8Json)
                    }
                }
            }
            "array" -> {
                if (wire != "ARRAY") throw ProtocolException("$path: array requires ARRAY wire type")
                val max = schema.get("maxItems") ?: schema.get("x-udas-max-items")
                if (max == null || !max.isIntegralNumber || max.intValue() < 0) throw ProtocolException("$path: array requires finite maxItems")
                if (!schema.path("items").isObject) throw ProtocolException("$path: array requires an items Schema")
                validateWireSchema(schema["items"], "$path.items", allowUtf8Json)
            }
            "boolean" -> {
                if (wire != "U8" || schema.path("x-udas-false").asInt(-1) != 0 || schema.path("x-udas-true").asInt(-1) != 1) {
                    throw ProtocolException("$path: boolean requires U8 false=0 true=1")
                }
            }
            "string" -> {
                val expected = if (schema.path("contentEncoding").asText() == "base64") "BYTES" else "UTF8"
                if (wire != expected) throw ProtocolException("$path: string requires $expected")
                if (!schema.path("x-udas-max-bytes").isIntegralNumber || schema.path("x-udas-max-bytes").intValue() < 1) {
                    throw ProtocolException("$path: string requires positive x-udas-max-bytes")
                }
            }
            "integer", "number" -> {
                if (schema.has("x-udas-scale") && !schema["x-udas-scale"].isIntegralNumber) throw ProtocolException("$path: x-udas-scale must be an integer")
                if (schema.has("x-udas-resolution") && schema["x-udas-resolution"].decimalValue() <= BigDecimal.ZERO) {
                    throw ProtocolException("$path: x-udas-resolution must be positive")
                }
                if (wire !in numeric) throw ProtocolException("$path: numeric Schema requires a numeric wire type")
                if (type == "integer" && wire in floats) throw ProtocolException("$path: integer Schema cannot use a floating wire type")
                if (type == "number" && wire in (unsigned + signed) && !schema.has("x-udas-scale")) {
                    throw ProtocolException("$path: fixed-point number requires x-udas-scale")
                }
            }
            else -> throw ProtocolException("$path: unsupported or missing logical type $type")
        }
    }

    fun encodeValue(schema: JsonNode, value: JsonNode, allowUtf8Json: Boolean = false): ByteArray {
        validateWireSchema(schema, allowUtf8Json = allowUtf8Json)
        validateJson(schema, value)
        val payload = encodePayload(schema, value, allowUtf8Json)
        if (schema.path("type").asText() == "object" && schema.path("x-udas-wire-type").asText() == "NESTED_TLV") return payload
        return ProtocolCodec.encodeTlv(1, payload)
    }

    fun decodeValue(schema: JsonNode, raw: ByteArray, allowUtf8Json: Boolean = false): JsonNode {
        validateWireSchema(schema, allowUtf8Json = allowUtf8Json)
        val value = if (schema.path("type").asText() == "object" && schema.path("x-udas-wire-type").asText() == "NESTED_TLV") {
            decodeObject(schema, raw, allowUtf8Json)
        } else {
            if (raw.size < 4) throw ProtocolException("root scalar/array wrapper is missing")
            val h = ByteBuffer.wrap(raw, 0, 4).order(ByteOrder.LITTLE_ENDIAN)
            val type = h.short.toInt() and 0xFFFF
            val length = h.short.toInt() and 0xFFFF
            if ((type and 0x7FFF) != 1 || (type and 0x8000) == 0 || length != raw.size - 4) {
                throw ProtocolException("invalid root value wrapper")
            }
            decodePayload(schema, raw.copyOfRange(4, raw.size), allowUtf8Json)
        }
        validateJson(schema, value)
        return value
    }

    private fun validateJson(schema: JsonNode, value: JsonNode) {
        val validator = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012).getSchema(schema)
        val errors = validator.validate(value)
        if (errors.isNotEmpty()) throw ProtocolException("value does not satisfy Schema: ${errors.first().message}")
    }

    private fun encodePayload(schema: JsonNode, value: JsonNode, allowUtf8Json: Boolean): ByteArray {
        return when (schema.path("type").asText()) {
            "object" -> when (schema.path("x-udas-wire-type").asText()) {
                "NESTED_TLV" -> {
                    if (!value.isObject) throw ProtocolException("object value required")
                    val props = schema.path("properties")
                    val names = if (props.isObject) props.fieldNames().asSequence().toSet() else emptySet()
                    val unknown = value.fieldNames().asSequence().filter { it !in names }.toList()
                    if (unknown.isNotEmpty()) throw ProtocolException("object contains members without Schema IDs: ${unknown.sorted()}")
                    val entries = mutableListOf<Pair<Int, ByteArray>>()
                    if (props.isObject) {
                        val it = props.fields()
                        while (it.hasNext()) {
                            val entry = it.next()
                            if (value.has(entry.key)) {
                                val child = entry.value
                                val id = child.path("x-udas-member-id").asInt()
                                val payload = encodePayload(child, value[entry.key], allowUtf8Json)
                                entries += id to ProtocolCodec.encodeTlv(id, payload, child.path("x-udas-critical").asBoolean(true))
                            }
                        }
                    }
                    entries.sortedBy { it.first }.fold(ByteArray(0)) { acc, item -> acc + item.second }
                }
                "UTF8_JSON" -> {
                    if (!allowUtf8Json) throw ProtocolException("UTF8_JSON is reserved for the core bootstrap Property")
                    mapper.writeValueAsBytes(value)
                }
                else -> throw ProtocolException("unsupported object wire type")
            }
            "array" -> encodeArray(schema, value)
            else -> encodePrimitive(schema, value)
        }
    }

    private fun decodePayload(schema: JsonNode, raw: ByteArray, allowUtf8Json: Boolean): JsonNode {
        return when (schema.path("type").asText()) {
            "object" -> when (schema.path("x-udas-wire-type").asText()) {
                "NESTED_TLV" -> decodeObject(schema, raw, allowUtf8Json)
                "UTF8_JSON" -> {
                    if (!allowUtf8Json) throw ProtocolException("UTF8_JSON is reserved for the core bootstrap Property")
                    try { mapper.readTree(strictUtf8(raw)) } catch (ex: Exception) { throw ProtocolException("invalid UTF8_JSON document", ex) }
                }
                else -> throw ProtocolException("unsupported object wire type")
            }
            "array" -> decodeArray(schema, raw, allowUtf8Json)
            else -> decodePrimitive(schema, raw)
        }
    }

    private fun encodePrimitive(schema: JsonNode, value: JsonNode): ByteArray {
        val type = schema.path("type").asText()
        val wire = schema.path("x-udas-wire-type").asText()
        if (type == "boolean") {
            if (!value.isBoolean) throw ProtocolException("boolean value required")
            return byteArrayOf((if (value.booleanValue()) schema.path("x-udas-true").asInt() else schema.path("x-udas-false").asInt()).toByte())
        }
        if (type == "string") {
            if (!value.isTextual) throw ProtocolException("string value required")
            val raw = if (wire == "BYTES") {
                try { Base64.getDecoder().decode(value.textValue()) } catch (ex: Exception) { throw ProtocolException("BYTES value must be valid base64", ex) }
            } else value.textValue().toByteArray(Charsets.UTF_8)
            if (raw.size > schema.path("x-udas-max-bytes").asInt()) throw ProtocolException("string/bytes value exceeds x-udas-max-bytes")
            return raw
        }
        if (type == "integer" || type == "number") {
            if (wire in floats) {
                val n = value.doubleValue()
                if (!n.isFinite()) throw ProtocolException("NaN and Infinity are not supported")
                val raw = if (wire == "F32") ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN).putFloat(n.toFloat()).array()
                    else ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putDouble(n).array()
                val represented = if (wire == "F32") ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN).float.toDouble()
                    else ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN).double
                if (schema.has("x-udas-resolution")) {
                    if (kotlin.math.abs(represented - n) > schema["x-udas-resolution"].doubleValue() / 2.0) {
                        throw ProtocolException("floating representation error exceeds half the declared resolution")
                    }
                } else if (represented != n) throw ProtocolException("floating value is not exactly representable; declare x-udas-resolution")
                return raw
            }
            val rawValue = if (type == "integer" && !schema.has("x-udas-scale")) {
                if (!value.isIntegralNumber) throw ProtocolException("integer value required")
                value.bigIntegerValue()
            } else {
                val scale = schema.path("x-udas-scale").asInt()
                try { value.decimalValue().scaleByPowerOfTen(scale).toBigIntegerExact() }
                catch (ex: ArithmeticException) { throw ProtocolException("value cannot be represented at the declared scale", ex) }
            }
            val bits = wire.drop(1).toInt()
            val isSigned = wire in signed
            val min = if (isSigned) BigInteger.ONE.shiftLeft(bits - 1).negate() else BigInteger.ZERO
            val max = if (isSigned) BigInteger.ONE.shiftLeft(bits - 1).subtract(BigInteger.ONE) else BigInteger.ONE.shiftLeft(bits).subtract(BigInteger.ONE)
            if (rawValue < min || rawValue > max) throw ProtocolException("numeric value is outside wire range")
            return toLittleEndian(rawValue, bits / 8)
        }
        throw ProtocolException("unsupported primitive type $type")
    }

    private fun decodePrimitive(schema: JsonNode, raw: ByteArray): JsonNode {
        val type = schema.path("type").asText()
        val wire = schema.path("x-udas-wire-type").asText()
        if (type == "boolean") {
            if (raw.size != 1) throw ProtocolException("invalid Boolean wire length")
            val value = raw[0].toInt() and 0xFF
            if (value != schema.path("x-udas-false").asInt() && value != schema.path("x-udas-true").asInt()) throw ProtocolException("invalid Boolean wire value")
            return mapper.nodeFactory.booleanNode(value == schema.path("x-udas-true").asInt())
        }
        if (type == "string") {
            if (raw.size > schema.path("x-udas-max-bytes").asInt()) throw ProtocolException("string/bytes value exceeds x-udas-max-bytes")
            return if (wire == "BYTES") mapper.nodeFactory.textNode(Base64.getEncoder().encodeToString(raw))
                else mapper.nodeFactory.textNode(strictUtf8(raw))
        }
        if (type == "integer" || type == "number") {
            if (wire in floats) {
                val size = if (wire == "F32") 4 else 8
                if (raw.size != size) throw ProtocolException("invalid floating wire length")
                val b = ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN)
                val n = if (wire == "F32") b.float.toDouble() else b.double
                if (!n.isFinite()) throw ProtocolException("NaN and Infinity are not supported")
                return mapper.nodeFactory.numberNode(n)
            }
            val size = wire.drop(1).toInt() / 8
            if (raw.size != size) throw ProtocolException("invalid integer wire length")
            val number = fromLittleEndian(raw, wire in signed)
            if (schema.has("x-udas-scale")) {
                return mapper.nodeFactory.numberNode(BigDecimal(number).scaleByPowerOfTen(-schema.path("x-udas-scale").asInt()))
            }
            return mapper.nodeFactory.numberNode(number)
        }
        throw ProtocolException("unsupported primitive type $type")
    }

    private fun encodeArray(schema: JsonNode, value: JsonNode): ByteArray {
        if (!value.isArray) throw ProtocolException("array value required")
        val max = (schema.get("maxItems") ?: schema.get("x-udas-max-items")).asInt()
        if (value.size() > max || value.size() > 0xFFFF) throw ProtocolException("array exceeds maxItems")
        val out = ByteArray(2).also { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).putShort(value.size().toShort()) }.toMutableList()
        for (item in value) {
            val encoded = encodePayload(schema["items"], item, false)
            if (encoded.size > 0xFFFF) throw ProtocolException("array element exceeds U16 length")
            out += ByteArray(2).also { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).putShort(encoded.size.toShort()) }.toList()
            out += encoded.toList()
        }
        return out.toByteArray()
    }

    private fun decodeArray(schema: JsonNode, raw: ByteArray, allowUtf8Json: Boolean): JsonNode {
        if (raw.size < 2) throw ProtocolException("truncated ARRAY count")
        val count = ByteBuffer.wrap(raw, 0, 2).order(ByteOrder.LITTLE_ENDIAN).short.toInt() and 0xFFFF
        val max = (schema.get("maxItems") ?: schema.get("x-udas-max-items")).asInt()
        if (count > max) throw ProtocolException("ARRAY count exceeds maxItems")
        var offset = 2
        val result = mapper.createArrayNode()
        repeat(count) {
            if (raw.size - offset < 2) throw ProtocolException("truncated ARRAY element length")
            val length = ByteBuffer.wrap(raw, offset, 2).order(ByteOrder.LITTLE_ENDIAN).short.toInt() and 0xFFFF
            offset += 2
            if (length > raw.size - offset) throw ProtocolException("truncated ARRAY element")
            result.add(decodePayload(schema["items"], raw.copyOfRange(offset, offset + length), allowUtf8Json))
            offset += length
        }
        if (offset != raw.size) throw ProtocolException("trailing bytes after ARRAY")
        return result
    }

    private fun decodeObject(schema: JsonNode, raw: ByteArray, allowUtf8Json: Boolean): JsonNode {
        val byId = mutableMapOf<Int, Pair<String, JsonNode>>()
        val props = schema.path("properties")
        if (props.isObject) {
            val it = props.fields()
            while (it.hasNext()) {
                val entry = it.next()
                byId[entry.value.path("x-udas-member-id").asInt()] = entry.key to entry.value
            }
        }
        val result = mapper.createObjectNode()
        val seen = mutableSetOf<Int>()
        var offset = 0
        while (offset < raw.size) {
            if (raw.size - offset < 4) throw ProtocolException("truncated nested TLV header")
            val h = ByteBuffer.wrap(raw, offset, 4).order(ByteOrder.LITTLE_ENDIAN)
            val wireType = h.short.toInt() and 0xFFFF
            val length = h.short.toInt() and 0xFFFF
            offset += 4
            val id = wireType and 0x7FFF
            val critical = (wireType and 0x8000) != 0
            if (id == 0 || id == 0x7FFF) throw ProtocolException("reserved Schema-local member ID")
            if (length > raw.size - offset) throw ProtocolException("nested TLV length exceeds remaining bytes")
            if (!seen.add(id)) throw ProtocolException("duplicate Schema-local member ID $id")
            val value = raw.copyOfRange(offset, offset + length)
            offset += length
            val known = byId[id]
            if (known == null) {
                if (critical) throw ProtocolException("unknown critical Schema-local member ID $id")
                continue
            }
            val (name, child) = known
            if (critical != child.path("x-udas-critical").asBoolean(true)) throw ProtocolException("Critical bit mismatch for member $name")
            result.set<JsonNode>(name, decodePayload(child, value, allowUtf8Json))
        }
        return result
    }

    private fun toLittleEndian(value: BigInteger, size: Int): ByteArray {
        val source = value.toByteArray()
        return ByteArray(size) { index ->
            val sourceIndex = source.size - 1 - index
            if (sourceIndex >= 0) source[sourceIndex] else if (value.signum() < 0) 0xFF.toByte() else 0
        }
    }

    private fun fromLittleEndian(raw: ByteArray, signedValue: Boolean): BigInteger {
        val bigEndian = raw.reversedArray()
        return if (signedValue) BigInteger(bigEndian) else BigInteger(1, bigEndian)
    }

    private fun strictUtf8(raw: ByteArray): String {
        try {
            return Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(raw)).toString()
        } catch (ex: Exception) {
            throw ProtocolException("invalid UTF-8", ex)
        }
    }
}
