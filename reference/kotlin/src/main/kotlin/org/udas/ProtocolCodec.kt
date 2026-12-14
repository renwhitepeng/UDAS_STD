package org.udas

import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.charset.CodingErrorAction

class ProtocolException(message: String, cause: Throwable? = null) : IllegalArgumentException(message, cause)

enum class MessageType(val wire: Int) {
    REQUEST(0x01), RESPONSE(0x02), EVENT(0x03), CONTROL(0x04);

    companion object {
        fun fromWire(value: Int): MessageType = entries.firstOrNull { it.wire == value }
            ?: throw ProtocolException("unknown Message Type")
    }
}

enum class ResourceKind(val wire: Int) { PROPERTY(1), OPERATION(2), EVENT(3) }

enum class ResultStatus(val wire: Int) {
    RECEIVED(1), ACCEPTED(2), COMPLETED(3), FAILED(4), UNKNOWN(5)
}

data class TlvField(val fieldId: Int, val value: ByteArray, val critical: Boolean = true)
data class UdasMessage(val messageType: MessageType, val transactionId: Long, val fields: Map<Int, TlvField>)

data class ProtocolInfo(
    val formatVersion: Int,
    val recordLength: Int,
    val protocolMajor: Int,
    val protocolMinor: Int,
    val profileMajor: Int,
    val profileMinor: Int,
    val maxLogicalMessage: Int,
    val extensions: ByteArray
) {
    val baseCompatible: Boolean get() = protocolMajor == 1 && profileMajor == 1 && maxLogicalMessage >= 4096
}

object ProtocolCodec {
    private const val HEADER_LENGTH = 12
    private val allowed: Map<Int, Set<MessageType>> = mapOf(
        1 to setOf(MessageType.CONTROL),
        2 to setOf(MessageType.REQUEST),
        3 to setOf(MessageType.REQUEST, MessageType.RESPONSE, MessageType.EVENT),
        4 to setOf(MessageType.REQUEST),
        5 to setOf(MessageType.RESPONSE),
        6 to setOf(MessageType.RESPONSE),
        7 to setOf(MessageType.RESPONSE),
        8 to setOf(MessageType.RESPONSE),
        9 to setOf(MessageType.REQUEST),
        10 to setOf(MessageType.RESPONSE, MessageType.EVENT),
        11 to setOf(MessageType.EVENT),
        12 to setOf(MessageType.EVENT),
        13 to setOf(MessageType.EVENT),
        14 to setOf(MessageType.RESPONSE, MessageType.EVENT),
        15 to setOf(MessageType.REQUEST, MessageType.RESPONSE, MessageType.EVENT),
        16 to setOf(MessageType.CONTROL),
        17 to setOf(MessageType.CONTROL),
        18 to setOf(MessageType.CONTROL),
        19 to setOf(MessageType.CONTROL),
        20 to setOf(MessageType.CONTROL),
        21 to setOf(MessageType.CONTROL),
        22 to setOf(MessageType.CONTROL),
        23 to setOf(MessageType.CONTROL),
        24 to setOf(MessageType.RESPONSE),
        25 to setOf(MessageType.EVENT)
    )
    private val fixedLengths = mapOf(
        1 to 2, 2 to 1, 6 to 1, 7 to 1, 8 to 2, 9 to 16, 10 to 16,
        12 to 4, 13 to 4, 14 to 8, 15 to 4, 16 to 1, 17 to 2,
        18 to 2, 19 to 1, 20 to 4, 22 to 4, 23 to 4
    )
    private val utf8Fields = setOf(3, 11, 21, 24)

    fun encodeTlv(fieldId: Int, value: ByteArray, critical: Boolean = true): ByteArray {
        if (fieldId !in 1..0x7FFE) throw ProtocolException("Field ID must be in 1..0x7FFE")
        if (value.size > 0xFFFF) throw ProtocolException("TLV value exceeds U16 length")
        val out = ByteBuffer.allocate(4 + value.size).order(ByteOrder.LITTLE_ENDIAN)
        out.putShort((fieldId or if (critical) 0x8000 else 0).toShort())
        out.putShort(value.size.toShort())
        out.put(value)
        return out.array()
    }

    fun decodeTlvSequence(raw: ByteArray, messageType: MessageType? = null, topLevel: Boolean = false): Map<Int, TlvField> {
        val fields = linkedMapOf<Int, TlvField>()
        var offset = 0
        while (offset < raw.size) {
            if (raw.size - offset < 4) throw ProtocolException("truncated TLV header")
            val header = ByteBuffer.wrap(raw, offset, 4).order(ByteOrder.LITTLE_ENDIAN)
            val wireType = header.short.toInt() and 0xFFFF
            val length = header.short.toInt() and 0xFFFF
            offset += 4
            val fieldId = wireType and 0x7FFF
            val critical = (wireType and 0x8000) != 0
            if (fieldId == 0) throw ProtocolException("Field ID zero is reserved")
            if (fieldId == 0x7FFF) throw ProtocolException("Field ID 0x7FFF is reserved")
            if (length > raw.size - offset) throw ProtocolException("TLV value exceeds remaining payload")
            val value = raw.copyOfRange(offset, offset + length)
            offset += length
            if (fields.containsKey(fieldId)) throw ProtocolException("duplicate Field ID $fieldId")
            if (topLevel) {
                val permitted = allowed[fieldId]
                if (permitted == null) {
                    if (critical) throw ProtocolException("unknown critical Field ID $fieldId")
                    continue
                }
                if (messageType == null || messageType !in permitted) {
                    throw ProtocolException("Field ID $fieldId is not valid in $messageType")
                }
                fixedLengths[fieldId]?.let {
                    if (length != it) throw ProtocolException("Field ID $fieldId must be $it octets")
                }
                if (fieldId in utf8Fields) strictUtf8(value, "Field ID $fieldId")
            }
            fields[fieldId] = TlvField(fieldId, value, critical)
        }
        return fields
    }

    fun encodeMessage(type: MessageType, transactionId: Long, fields: List<TlvField>): ByteArray {
        if (transactionId !in 0..0xFFFF_FFFFL) throw ProtocolException("Transaction ID must fit U32")
        val payload = fields.fold(ByteArray(0)) { acc, field -> acc + encodeTlv(field.fieldId, field.value, field.critical) }
        if (payload.size > 0xFFFF) throw ProtocolException("message payload exceeds U16 length")
        val decoded = decodeTlvSequence(payload, type, true)
        validateMessageFields(type, decoded, transactionId)
        val header = ByteBuffer.allocate(HEADER_LENGTH).order(ByteOrder.LITTLE_ENDIAN)
        header.put(1.toByte())
        header.put(type.wire.toByte())
        header.put(0.toByte())
        header.put(HEADER_LENGTH.toByte())
        header.putShort(payload.size.toShort())
        header.putInt(transactionId.toInt())
        header.putShort(0.toShort())
        return header.array() + payload
    }

    fun decodeMessage(raw: ByteArray): UdasMessage {
        if (raw.size < HEADER_LENGTH) throw ProtocolException("truncated UDAS header")
        val input = ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN)
        val major = input.get().toInt() and 0xFF
        val typeValue = input.get().toInt() and 0xFF
        val flags = input.get().toInt() and 0xFF
        val headerLength = input.get().toInt() and 0xFF
        val payloadLength = input.short.toInt() and 0xFFFF
        val transactionId = input.int.toLong() and 0xFFFF_FFFFL
        val reserved = input.short.toInt() and 0xFFFF
        if (major != 1) throw ProtocolException("unsupported UDAS Protocol Major")
        if (headerLength != HEADER_LENGTH || flags != 0 || reserved != 0) throw ProtocolException("invalid UDAS base header")
        if (raw.size != headerLength + payloadLength) throw ProtocolException("payload length mismatch")
        val type = MessageType.fromWire(typeValue)
        val fields = decodeTlvSequence(raw.copyOfRange(HEADER_LENGTH, raw.size), type, true)
        validateMessageFields(type, fields, transactionId)
        return UdasMessage(type, transactionId, fields)
    }

    fun parseProtocolInfo(raw: ByteArray): ProtocolInfo {
        if (raw.size < 8) throw ProtocolException("truncated Protocol Info")
        val format = raw[0].toInt() and 0xFF
        val length = raw[1].toInt() and 0xFF
        val protocolMajor = raw[2].toInt() and 0xFF
        val protocolMinor = raw[3].toInt() and 0xFF
        val profileMajor = raw[4].toInt() and 0xFF
        val profileMinor = raw[5].toInt() and 0xFF
        if (format != 1) throw ProtocolException("unsupported Protocol Info format")
        if (length < 8 || length != raw.size) throw ProtocolException("Protocol Info record length mismatch")
        val maxMessage = ByteBuffer.wrap(raw, 6, 2).order(ByteOrder.LITTLE_ENDIAN).short.toInt() and 0xFFFF
        if (protocolMajor == 0 || profileMajor == 0 || maxMessage == 0) throw ProtocolException("invalid Protocol Info value")
        return ProtocolInfo(format, length, protocolMajor, protocolMinor, profileMajor, profileMinor, maxMessage, raw.copyOfRange(8, raw.size))
    }

    private fun validateMessageFields(type: MessageType, fields: Map<Int, TlvField>, transactionId: Long) {
        fields[3]?.let {
            if (it.value.isEmpty() || it.value.size > 128) throw ProtocolException("RESOURCE_ID must contain 1..128 UTF-8 octets")
        }
        when (type) {
            MessageType.REQUEST, MessageType.RESPONSE -> if (transactionId == 0L) throw ProtocolException("REQUEST/RESPONSE Transaction ID must be non-zero")
            MessageType.EVENT -> if (transactionId != 0L) throw ProtocolException("EVENT Transaction ID must be zero")
            MessageType.CONTROL -> Unit
        }
        when (type) {
            MessageType.REQUEST -> {
                if (2 !in fields || 3 !in fields) throw ProtocolException("REQUEST requires RESOURCE_KIND and RESOURCE_ID")
                val kind = fields.getValue(2).value[0].toInt() and 0xFF
                if (kind !in setOf(ResourceKind.PROPERTY.wire, ResourceKind.OPERATION.wire)) throw ProtocolException("REQUEST RESOURCE_KIND must be PROPERTY or OPERATION")
                if (kind == ResourceKind.OPERATION.wire && 4 !in fields) throw ProtocolException("Operation Invoke requires ARGUMENTS")
                fields[4]?.let { decodeTlvSequence(it.value) }
            }
            MessageType.RESPONSE -> {
                val status = fields[6]?.value?.firstOrNull()?.toInt()?.and(0xFF)
                    ?: throw ProtocolException("RESPONSE requires a valid RESULT_STATUS")
                if (status !in 1..5) throw ProtocolException("RESPONSE requires a valid RESULT_STATUS")
                if (status == ResultStatus.FAILED.wire || status == ResultStatus.UNKNOWN.wire) {
                    if (7 !in fields || 8 !in fields) throw ProtocolException("FAILED/UNKNOWN requires ERROR_DOMAIN and ERROR_CODE")
                } else if (7 in fields || 8 in fields) throw ProtocolException("successful RESPONSE must not carry error fields")
                fields[5]?.let { decodeTlvSequence(it.value) }
            }
            MessageType.EVENT -> {
                if (3 !in fields || 25 !in fields || fields.getValue(3).value.isEmpty()) throw ProtocolException("EVENT requires RESOURCE_ID and EVENT_PAYLOAD")
                decodeTlvSequence(fields.getValue(25).value)
            }
            MessageType.CONTROL -> {
                val opcodeField = fields[1] ?: throw ProtocolException("CONTROL requires one U16 CONTROL_OPCODE")
                if (opcodeField.value.size != 2) throw ProtocolException("CONTROL requires one U16 CONTROL_OPCODE")
                val opcode = ByteBuffer.wrap(opcodeField.value).order(ByteOrder.LITTLE_ENDIAN).short.toInt() and 0xFFFF
                if (opcode in setOf(1, 2, 3) && transactionId != 0L) throw ProtocolException("base Session handshake CONTROL opcodes require Transaction ID zero")
            }
        }
    }

    private fun strictUtf8(raw: ByteArray, label: String) {
        try {
            Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(raw))
        } catch (ex: Exception) {
            throw ProtocolException("$label is not valid UTF-8", ex)
        }
    }
}
