#include "udas_codec.h"

static uint16_t rd16(const uint8_t *p) { return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8)); }
static uint32_t rd32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }

/* Message-type mask bits: REQUEST=0x01, RESPONSE=0x02, EVENT=0x04, CONTROL=0x08. */
static uint8_t field_message_mask(uint16_t id) {
    switch (id) {
        case 1u: return 0x08u;                         /* CONTROL_OPCODE */
        case 2u: return 0x01u;                         /* RESOURCE_KIND */
        case 3u: return 0x07u;                         /* RESOURCE_ID */
        case 4u: return 0x01u;                         /* ARGUMENTS */
        case 5u: case 6u: case 7u: case 8u: return 0x02u; /* RESPONSE fields */
        case 9u: return 0x01u;                         /* REQUEST_TOKEN */
        case 10u: return 0x06u;                        /* OPERATION_INSTANCE_ID */
        case 11u: case 12u: case 13u: return 0x04u;    /* EVENT fields */
        case 14u: return 0x06u;                        /* TIMESTAMP_UTC_MS */
        case 15u: return 0x07u;                        /* STATE_VERSION */
        case 16u: case 17u: case 18u: case 19u:
        case 20u: case 21u: case 22u: case 23u: return 0x08u;
        case 24u: return 0x02u;                        /* DETAIL */
        case 25u: return 0x04u;                        /* EVENT_PAYLOAD */
        default: return 0u;
    }
}

static int field_is_known(uint16_t id) { return id >= 1u && id <= 25u; }

udas_status_t udas_decode_message(const uint8_t *buf, size_t len, udas_message_view_t *out) {
    uint16_t payload_len;
    uint8_t type, header_len, type_mask;
    uint32_t transaction_id;
    uint32_t seen_fields = 0u;
    unsigned control_opcode_count = 0u;

    if (buf == NULL || out == NULL) return UDAS_ERR_ARGUMENT;
    if (len < UDAS_HEADER_SIZE) return UDAS_ERR_TRUNCATED;

    type = buf[1];
    header_len = buf[3];
    payload_len = rd16(&buf[4]);
    transaction_id = rd32(&buf[6]);

    /* Header extensions are not defined by the base profile; reject rather than skip them. */
    if (buf[0] == 0u || header_len != UDAS_HEADER_SIZE || buf[2] != 0u ||
        buf[10] != 0u || buf[11] != 0u) return UDAS_ERR_HEADER;
    if (type < UDAS_MSG_REQUEST || type > UDAS_MSG_CONTROL) return UDAS_ERR_TYPE;
    if ((size_t)payload_len != len - UDAS_HEADER_SIZE) return UDAS_ERR_LENGTH;
    if ((type == UDAS_MSG_REQUEST || type == UDAS_MSG_RESPONSE) && transaction_id == 0u)
        return UDAS_ERR_TRANSACTION;
    if (type == UDAS_MSG_EVENT && transaction_id != 0u) return UDAS_ERR_TRANSACTION;

    out->protocol_major = buf[0];
    out->message_type = type;
    out->flags = buf[2];
    out->header_length = header_len;
    out->payload_length = payload_len;
    out->transaction_id = transaction_id;
    out->payload = &buf[UDAS_HEADER_SIZE];
    type_mask = (uint8_t)(1u << (type - 1u));

    /* Validate TLV framing, known field placement, uniqueness and criticality. */
    {
        size_t offset = 0u;
        udas_tlv_view_t tlv;
        udas_status_t st;
        while (offset < payload_len) {
            st = udas_tlv_next(out->payload, payload_len, &offset, &tlv);
            if (st != UDAS_OK) return st;
            if (field_is_known(tlv.field_id)) {
                uint32_t bit = (uint32_t)1u << (tlv.field_id - 1u);
                if ((seen_fields & bit) != 0u) return UDAS_ERR_DUPLICATE_FIELD;
                seen_fields |= bit;
                if ((field_message_mask(tlv.field_id) & type_mask) == 0u)
                    return UDAS_ERR_FIELD_MESSAGE;
            } else if (tlv.critical != 0u) {
                return UDAS_ERR_UNKNOWN_CRITICAL_FIELD;
            }
            if (tlv.field_id == 1u) {
                if (tlv.length != 2u) return UDAS_ERR_CONTROL_OPCODE;
                ++control_opcode_count;
            }
        }
    }

    if (type == UDAS_MSG_CONTROL && control_opcode_count != 1u)
        return UDAS_ERR_CONTROL_OPCODE;
    if (type != UDAS_MSG_CONTROL && control_opcode_count != 0u)
        return UDAS_ERR_FIELD_MESSAGE;
    return UDAS_OK;
}

udas_status_t udas_tlv_next(const uint8_t *payload, size_t payload_len, size_t *offset, udas_tlv_view_t *out) {
    uint16_t raw_type, value_len;
    size_t pos;
    if (payload == NULL || offset == NULL || out == NULL) return UDAS_ERR_ARGUMENT;
    pos = *offset;
    if (pos == payload_len) return UDAS_END;
    if (pos > payload_len || payload_len - pos < UDAS_TLV_HEADER_SIZE) return UDAS_ERR_TLV;
    raw_type = rd16(&payload[pos]);
    value_len = rd16(&payload[pos + 2u]);
    if ((raw_type & UDAS_TLV_FIELD_MASK) == 0u) return UDAS_ERR_TLV;
    pos += UDAS_TLV_HEADER_SIZE;
    if ((size_t)value_len > payload_len - pos) return UDAS_ERR_TLV;
    out->field_id = (uint16_t)(raw_type & UDAS_TLV_FIELD_MASK);
    out->critical = (uint8_t)((raw_type & UDAS_TLV_CRITICAL) != 0u);
    out->length = value_len;
    out->value = &payload[pos];
    *offset = pos + value_len;
    return UDAS_OK;
}


udas_status_t udas_decode_protocol_info(const uint8_t *buf, size_t len, udas_protocol_info_t *out) {
    uint8_t record_length;
    if (buf == NULL || out == NULL) return UDAS_ERR_ARGUMENT;
    if (len < UDAS_PROTOCOL_INFO_V1_SIZE) return UDAS_ERR_TRUNCATED;
    if (buf[0] != 1u) return UDAS_ERR_VERSION;
    record_length = buf[1];
    if (record_length < UDAS_PROTOCOL_INFO_V1_SIZE || (size_t)record_length != len)
        return UDAS_ERR_LENGTH;
    if (buf[2] == 0u || buf[4] == 0u) return UDAS_ERR_HEADER;
    if (rd16(&buf[6]) == 0u) return UDAS_ERR_HEADER;

    out->format_version = buf[0];
    out->record_length = record_length;
    out->protocol_major = buf[2];
    out->protocol_minor = buf[3];
    out->profile_major = buf[4];
    out->profile_minor = buf[5];
    out->max_logical_message = rd16(&buf[6]);
    out->extensions = len > UDAS_PROTOCOL_INFO_V1_SIZE ? &buf[UDAS_PROTOCOL_INFO_V1_SIZE] : NULL;
    out->extensions_length = len - UDAS_PROTOCOL_INFO_V1_SIZE;
    return UDAS_OK;
}

int udas_protocol_info_is_base_compatible(const udas_protocol_info_t *info) {
    if (info == NULL || info->format_version != 1u || info->record_length < UDAS_PROTOCOL_INFO_V1_SIZE) return 0;
    return info->protocol_major == 1u &&
           info->profile_major == 1u &&
           info->max_logical_message >= UDAS_BASE_MIN_LOGICAL_MESSAGE;
}
