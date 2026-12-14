#ifndef UDAS_CODEC_H
#define UDAS_CODEC_H
#include <stddef.h>
#include <stdint.h>

#define UDAS_HEADER_SIZE 12u
#define UDAS_TLV_HEADER_SIZE 4u
#define UDAS_TLV_CRITICAL 0x8000u
#define UDAS_TLV_FIELD_MASK 0x7FFFu
#define UDAS_PROTOCOL_INFO_V1_SIZE 8u
#define UDAS_BASE_MIN_LOGICAL_MESSAGE 4096u

typedef enum { UDAS_MSG_REQUEST=1, UDAS_MSG_RESPONSE=2, UDAS_MSG_EVENT=3, UDAS_MSG_CONTROL=4 } udas_message_type_t;
typedef enum {
    UDAS_OK=0, UDAS_ERR_ARGUMENT, UDAS_ERR_TRUNCATED, UDAS_ERR_HEADER,
    UDAS_ERR_LENGTH, UDAS_ERR_TYPE, UDAS_ERR_TRANSACTION, UDAS_ERR_TLV,
    UDAS_ERR_UNKNOWN_CRITICAL_FIELD, UDAS_ERR_DUPLICATE_FIELD,
    UDAS_ERR_FIELD_MESSAGE, UDAS_ERR_CONTROL_OPCODE, UDAS_ERR_VERSION, UDAS_END
} udas_status_t;
typedef struct { uint8_t protocol_major; uint8_t message_type; uint8_t flags; uint8_t header_length; uint16_t payload_length; uint32_t transaction_id; const uint8_t *payload; } udas_message_view_t;
typedef struct { uint16_t field_id; uint8_t critical; uint16_t length; const uint8_t *value; } udas_tlv_view_t;
typedef struct {
    uint8_t format_version;
    uint8_t record_length;
    uint8_t protocol_major;
    uint8_t protocol_minor;
    uint8_t profile_major;
    uint8_t profile_minor;
    uint16_t max_logical_message;
    const uint8_t *extensions;
    size_t extensions_length;
} udas_protocol_info_t;

udas_status_t udas_decode_message(const uint8_t *buf, size_t len, udas_message_view_t *out);
udas_status_t udas_tlv_next(const uint8_t *payload, size_t payload_len, size_t *offset, udas_tlv_view_t *out);
udas_status_t udas_decode_protocol_info(const uint8_t *buf, size_t len, udas_protocol_info_t *out);
int udas_protocol_info_is_base_compatible(const udas_protocol_info_t *info);
#endif
