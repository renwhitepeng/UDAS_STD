#include "udas_codec.h"

static uint16_t rd16(const uint8_t *p) { return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8)); }
static uint32_t rd32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }

udas_status_t udas_decode_message(const uint8_t *buf, size_t len, udas_message_view_t *out) {
    uint16_t payload_len;
    uint8_t type, header_len;
    uint32_t transaction_id;
    if (buf == NULL || out == NULL) return UDAS_ERR_ARGUMENT;
    if (len < UDAS_HEADER_SIZE) return UDAS_ERR_TRUNCATED;
    type = buf[1]; header_len = buf[3]; payload_len = rd16(&buf[4]); transaction_id = rd32(&buf[6]);
    if (buf[0] == 0u || header_len < UDAS_HEADER_SIZE || (size_t)header_len > len) return UDAS_ERR_HEADER;
    if (type < UDAS_MSG_REQUEST || type > UDAS_MSG_CONTROL) return UDAS_ERR_TYPE;
    if ((size_t)payload_len != len - (size_t)header_len) return UDAS_ERR_LENGTH;
    if ((type == UDAS_MSG_REQUEST || type == UDAS_MSG_RESPONSE) && transaction_id == 0u) return UDAS_ERR_TRANSACTION;
    if (type == UDAS_MSG_EVENT && transaction_id != 0u) return UDAS_ERR_TRANSACTION;
    if (buf[10] != 0u || buf[11] != 0u) return UDAS_ERR_HEADER;
    out->protocol_major = buf[0]; out->message_type = type; out->flags = buf[2];
    out->header_length = header_len; out->payload_length = payload_len; out->transaction_id = transaction_id;
    out->payload = &buf[header_len];
    /* Validate TLV framing before exposing the message to higher layers. */
    { size_t offset = 0u; udas_tlv_view_t tlv; udas_status_t st;
      while (offset < payload_len) { st = udas_tlv_next(out->payload, payload_len, &offset, &tlv); if (st != UDAS_OK) return st; }
    }
    return UDAS_OK;
}

udas_status_t udas_tlv_next(const uint8_t *payload, size_t payload_len, size_t *offset, udas_tlv_view_t *out) {
    uint16_t raw_type, value_len; size_t pos;
    if (payload == NULL || offset == NULL || out == NULL) return UDAS_ERR_ARGUMENT;
    pos = *offset;
    if (pos == payload_len) return UDAS_END;
    if (pos > payload_len || payload_len - pos < UDAS_TLV_HEADER_SIZE) return UDAS_ERR_TLV;
    raw_type = rd16(&payload[pos]); value_len = rd16(&payload[pos + 2u]);
    if ((raw_type & UDAS_TLV_FIELD_MASK) == 0u) return UDAS_ERR_TLV;
    pos += UDAS_TLV_HEADER_SIZE;
    if ((size_t)value_len > payload_len - pos) return UDAS_ERR_TLV;
    out->field_id = (uint16_t)(raw_type & UDAS_TLV_FIELD_MASK);
    out->critical = (uint8_t)((raw_type & UDAS_TLV_CRITICAL) != 0u);
    out->length = value_len; out->value = &payload[pos];
    *offset = pos + value_len;
    return UDAS_OK;
}
