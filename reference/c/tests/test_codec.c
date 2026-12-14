#include "../src/udas_codec.h"
#include <assert.h>
#include <stdint.h>

int main(void) {
    const uint8_t event_empty[] = {0x01,0x03,0x00,0x0C,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00};
    const uint8_t request_tlv[] = {0x01,0x01,0x00,0x0C,0x05,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x01,0x80,0x01,0x00,0x61};
    const uint8_t bad_len[] = {0x01,0x01,0x00,0x0C,0x02,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x01,0x00,0x61};
    const uint8_t bad_tlv[] = {0x01,0x01,0x00,0x0C,0x04,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x01,0x80,0x02,0x00};
    const uint8_t bad_event_tid[] = {0x01,0x03,0x00,0x0C,0x00,0x00,0x01,0x00,0x00,0x00,0x00,0x00};
    const uint8_t extended_header[] = {0x01,0x03,0x00,0x0D,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0xAA};
    udas_message_view_t view; udas_tlv_view_t tlv; size_t offset;
    assert(udas_decode_message(event_empty, sizeof(event_empty), &view) == UDAS_OK);
    assert(view.message_type == UDAS_MSG_EVENT && view.transaction_id == 0u);
    assert(udas_decode_message(request_tlv, sizeof(request_tlv), &view) == UDAS_OK);
    offset = 0u;
    assert(udas_tlv_next(view.payload, view.payload_length, &offset, &tlv) == UDAS_OK);
    assert(tlv.field_id == 1u && tlv.critical == 1u && tlv.length == 1u && tlv.value[0] == 0x61u);
    assert(udas_tlv_next(view.payload, view.payload_length, &offset, &tlv) == UDAS_END);
    assert(udas_decode_message(bad_len, sizeof(bad_len), &view) == UDAS_ERR_LENGTH);
    assert(udas_decode_message(bad_tlv, sizeof(bad_tlv), &view) == UDAS_ERR_TLV);
    assert(udas_decode_message(bad_event_tid, sizeof(bad_event_tid), &view) == UDAS_ERR_TRANSACTION);
    assert(udas_decode_message(event_empty, 4u, &view) == UDAS_ERR_TRUNCATED);
    assert(udas_decode_message(extended_header, sizeof(extended_header), &view) == UDAS_OK);
    assert(view.payload_length == 0u);
    return 0;
}
