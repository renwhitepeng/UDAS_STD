#include "../src/udas_codec.h"
#include <assert.h>
#include <stdint.h>
#include <string.h>

int main(void) {
    const uint8_t event_empty[] = {0x01,0x03,0x00,0x0C,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00};
    const uint8_t event_payload[] = {0x01,0x03,0x00,0x0C,0x04,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x19,0x80,0x00,0x00};
    const uint8_t request_tlv[] = {0x01,0x01,0x00,0x0C,0x05,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x03,0x80,0x01,0x00,0x61};
    const uint8_t bad_len[] = {0x01,0x01,0x00,0x0C,0x02,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x01,0x00,0x61};
    const uint8_t bad_tlv[] = {0x01,0x01,0x00,0x0C,0x04,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x01,0x80,0x02,0x00};
    const uint8_t bad_event_tid[] = {0x01,0x03,0x00,0x0C,0x00,0x00,0x01,0x00,0x00,0x00,0x00,0x00};
    const uint8_t extended_header[] = {0x01,0x03,0x00,0x0D,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0xAA};
    const uint8_t unsupported_major[] = {0x02,0x03,0x00,0x0C,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00};
    const uint8_t reserved_field_id[] = {0x01,0x01,0x00,0x0C,0x04,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0xFF,0x7F,0x00,0x00};
    const uint8_t nonzero_flags[] = {0x01,0x03,0x01,0x0C,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00};
    const uint8_t unknown_critical[] = {0x01,0x01,0x00,0x0C,0x04,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x1A,0x80,0x00,0x00};
    const uint8_t duplicate_field[] = {0x01,0x01,0x00,0x0C,0x09,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x02,0x80,0x01,0x00,0x01,0x02,0x80,0x00,0x00};
    const uint8_t wrong_message_field[] = {0x01,0x01,0x00,0x0C,0x05,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x0B,0x80,0x01,0x00,0x78};
    const uint8_t event_payload_wrong_message[] = {0x01,0x01,0x00,0x0C,0x04,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x19,0x80,0x00,0x00};
    const uint8_t control_without_opcode[] = {0x01,0x04,0x00,0x0C,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00};
    const uint8_t control_bad_opcode_length[] = {0x01,0x04,0x00,0x0C,0x05,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x01,0x80,0x01,0x00,0x01};
    const uint8_t control_valid[] = {0x01,0x04,0x00,0x0C,0x06,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x01,0x80,0x02,0x00,0x01,0x00};
    const uint8_t control_hello_nonzero_tid[] = {0x01,0x04,0x00,0x0C,0x06,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x01,0x80,0x02,0x00,0x01,0x00};
    const uint8_t protocol_info_valid[] = {1,8,1,0,1,0,0x00,0x10};
    const uint8_t protocol_info_extended[] = {1,9,1,1,1,0,0x00,0x10,0xAA};
    const uint8_t protocol_info_bad_version[] = {2,8,1,0,1,0,0x00,0x10};
    const uint8_t protocol_info_bad_length[] = {1,9,1,0,1,0,0x00,0x10};
    const uint8_t protocol_info_zero_major[] = {1,8,0,0,1,0,0x00,0x10};
    const uint8_t protocol_info_small_limit[] = {1,8,1,0,1,0,0x00,0x08};
    const uint8_t protocol_info_truncated[] = {1,7,1,0,1,0,0x00};
    const uint8_t logical_message[12] = {0x01,0x01,0x00,0x0C,0x00,0x00,0x01,0x00,0x00,0x00,0x00,0x00};
    const uint8_t fragment_start_1[] = {0x01,0x01,0x00,0x0C,0x00,0x00,0x00,0x01,0x01,0x00,0x0C,0x00,0x00};
    const uint8_t fragment_end_1[] = {0x02,0x01,0x00,0x0C,0x00,0x06,0x00,0x01,0x00,0x00,0x00,0x00,0x00};
    const uint8_t fragment_overlap_same[] = {0x00,0x01,0x00,0x0C,0x00,0x04,0x00,0x00,0x00,0x01,0x00};
    const uint8_t fragment_overlap_conflict[] = {0x00,0x01,0x00,0x0C,0x00,0x04,0x00,0xFF,0x01,0x00,0x00};
    const uint8_t fragment_start_2[] = {0x01,0x02,0x00,0x0C,0x00,0x00,0x00,0x01,0x01,0x00,0x0C,0x00,0x00};
    const uint8_t fragment_end_2[] = {0x02,0x02,0x00,0x0C,0x00,0x06,0x00,0x01,0x00,0x00,0x00,0x00,0x00};
    const uint8_t fragment_bad_start[] = {0x00,0x01,0x00,0x0C,0x00,0x00,0x00,0x01,0x01,0x00,0x0C,0x00,0x00};
    const uint8_t fragment_reserved_flags[] = {0x05,0x01,0x00,0x0C,0x00,0x00,0x00,0x01,0x01,0x00,0x0C,0x00,0x00};
    const uint8_t fragment_zero_id[] = {0x01,0x00,0x00,0x0C,0x00,0x00,0x00,0x01,0x01,0x00,0x0C,0x00,0x00};
    const uint8_t fragment_jump_id[] = {0x01,0x03,0x00,0x0C,0x00,0x00,0x00,0x01,0x01,0x00,0x0C,0x00,0x00};
    const uint8_t fragment_end_3[] = {0x02,0x03,0x00,0x0C,0x00,0x06,0x00,0x01,0x00,0x00,0x00,0x00,0x00};
    const uint8_t fragment_id_ffff[] = {0x03,0xFF,0xFF,0x01,0x00,0x00,0x00,0xAA};
    const uint8_t fragment_total_mismatch[] = {0x02,0x01,0x00,0x0D,0x00,0x06,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x00};
    const uint8_t fragment_capacity_exceeded[] = {0x01,0x01,0x00,0x41,0x00,0x00,0x00,0xAA};
    const uint8_t fragment_wrong_end[] = {0x00,0x01,0x00,0x0C,0x00,0x06,0x00,0x01,0x00,0x00,0x00,0x00,0x00};
    const uint8_t fragment_no_data[] = {0x01,0x01,0x00,0x0C,0x00,0x00,0x00};
    uint8_t reassembly_buffer[64], coverage[8];
    udas_reassembly_t reassembly;
    int fragment_complete;
    udas_protocol_info_t info;
    udas_message_view_t view;
    udas_tlv_view_t tlv;
    size_t offset;

    assert(udas_decode_message(event_empty, sizeof(event_empty), &view) == UDAS_OK);
    assert(view.message_type == UDAS_MSG_EVENT && view.transaction_id == 0u);
    assert(udas_decode_message(event_payload, sizeof(event_payload), &view) == UDAS_OK);
    assert(udas_decode_message(request_tlv, sizeof(request_tlv), &view) == UDAS_OK);
    offset = 0u;
    assert(udas_tlv_next(view.payload, view.payload_length, &offset, &tlv) == UDAS_OK);
    assert(tlv.field_id == 3u && tlv.critical == 1u && tlv.length == 1u && tlv.value[0] == 0x61u);
    assert(udas_tlv_next(view.payload, view.payload_length, &offset, &tlv) == UDAS_END);

    assert(udas_decode_message(bad_len, sizeof(bad_len), &view) == UDAS_ERR_LENGTH);
    assert(udas_decode_message(bad_tlv, sizeof(bad_tlv), &view) == UDAS_ERR_TLV);
    assert(udas_decode_message(bad_event_tid, sizeof(bad_event_tid), &view) == UDAS_ERR_TRANSACTION);
    assert(udas_decode_message(event_empty, 4u, &view) == UDAS_ERR_TRUNCATED);
    assert(udas_decode_message(extended_header, sizeof(extended_header), &view) == UDAS_ERR_HEADER);
    assert(udas_decode_message(nonzero_flags, sizeof(nonzero_flags), &view) == UDAS_ERR_HEADER);
    assert(udas_decode_message(unsupported_major, sizeof(unsupported_major), &view) == UDAS_ERR_VERSION);
    assert(udas_decode_message(reserved_field_id, sizeof(reserved_field_id), &view) == UDAS_ERR_TLV);
    assert(udas_decode_message(unknown_critical, sizeof(unknown_critical), &view) == UDAS_ERR_UNKNOWN_CRITICAL_FIELD);
    assert(udas_decode_message(duplicate_field, sizeof(duplicate_field), &view) == UDAS_ERR_DUPLICATE_FIELD);
    assert(udas_decode_message(wrong_message_field, sizeof(wrong_message_field), &view) == UDAS_ERR_FIELD_MESSAGE);
    assert(udas_decode_message(event_payload_wrong_message, sizeof(event_payload_wrong_message), &view) == UDAS_ERR_FIELD_MESSAGE);
    assert(udas_decode_message(control_without_opcode, sizeof(control_without_opcode), &view) == UDAS_ERR_CONTROL_OPCODE);
    assert(udas_decode_message(control_bad_opcode_length, sizeof(control_bad_opcode_length), &view) == UDAS_ERR_CONTROL_OPCODE);
    assert(udas_decode_message(control_valid, sizeof(control_valid), &view) == UDAS_OK);
    assert(udas_decode_message(control_hello_nonzero_tid, sizeof(control_hello_nonzero_tid), &view) == UDAS_ERR_TRANSACTION);

    assert(udas_decode_protocol_info(protocol_info_valid, sizeof(protocol_info_valid), &info) == UDAS_OK);
    assert(info.protocol_major == 1u && info.profile_major == 1u && info.max_logical_message == 4096u);
    assert(udas_protocol_info_is_base_compatible(&info) == 1);
    assert(udas_decode_protocol_info(protocol_info_extended, sizeof(protocol_info_extended), &info) == UDAS_OK);
    assert(info.extensions_length == 1u && info.extensions[0] == 0xAAu);
    assert(udas_decode_protocol_info(protocol_info_bad_version, sizeof(protocol_info_bad_version), &info) == UDAS_ERR_VERSION);
    assert(udas_decode_protocol_info(protocol_info_truncated, sizeof(protocol_info_truncated), &info) == UDAS_ERR_TRUNCATED);
    assert(udas_decode_protocol_info(protocol_info_bad_length, sizeof(protocol_info_bad_length), &info) == UDAS_ERR_LENGTH);
    assert(udas_decode_protocol_info(protocol_info_zero_major, sizeof(protocol_info_zero_major), &info) == UDAS_ERR_HEADER);
    assert(udas_decode_protocol_info(protocol_info_small_limit, sizeof(protocol_info_small_limit), &info) == UDAS_OK);
    assert(udas_protocol_info_is_base_compatible(&info) == 0);

    assert(udas_reassembly_init(&reassembly, reassembly_buffer, sizeof(reassembly_buffer), coverage, sizeof(coverage) - 1u) == UDAS_ERR_LENGTH);
    assert(udas_reassembly_init(&reassembly, reassembly_buffer, sizeof(reassembly_buffer), coverage, sizeof(coverage)) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 100u, &fragment_complete) == UDAS_OK && fragment_complete == 0);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 110u, &fragment_complete) == UDAS_OK && fragment_complete == 0);
    assert(udas_reassembly_feed(&reassembly, fragment_end_1, sizeof(fragment_end_1), 120u, &fragment_complete) == UDAS_OK && fragment_complete == 1);
    assert(reassembly.message_length == sizeof(logical_message));
    assert(memcmp(reassembly_buffer, logical_message, sizeof(logical_message)) == 0);

    udas_reassembly_reset(&reassembly);
    assert(udas_reassembly_feed(&reassembly, fragment_end_1, sizeof(fragment_end_1), 200u, &fragment_complete) == UDAS_OK && fragment_complete == 0);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 210u, &fragment_complete) == UDAS_OK && fragment_complete == 1);
    assert(memcmp(reassembly_buffer, logical_message, sizeof(logical_message)) == 0);

    udas_reassembly_reset(&reassembly);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 300u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_overlap_same, sizeof(fragment_overlap_same), 310u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_end_1, sizeof(fragment_end_1), 320u, &fragment_complete) == UDAS_OK && fragment_complete == 1);

    udas_reassembly_reset(&reassembly);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 400u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_total_mismatch, sizeof(fragment_total_mismatch), 405u, &fragment_complete) == UDAS_ERR_FRAGMENT);

    udas_reassembly_reset(&reassembly);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 406u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_overlap_conflict, sizeof(fragment_overlap_conflict), 410u, &fragment_complete) == UDAS_ERR_FRAGMENT);
    assert(reassembly.active == 0u);

    udas_reassembly_reset(&reassembly);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 500u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_start_2, sizeof(fragment_start_2), 510u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_end_2, sizeof(fragment_end_2), 520u, &fragment_complete) == UDAS_OK && fragment_complete == 1);

    udas_reassembly_reset(&reassembly);
    assert(udas_reassembly_feed(&reassembly, fragment_start_2, sizeof(fragment_start_2), 530u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_end_2, sizeof(fragment_end_2), 540u, &fragment_complete) == UDAS_OK && fragment_complete == 1);

    udas_reassembly_reset(&reassembly);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 100u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_expire(&reassembly, 5100u, 5000u) == 1);
    assert(reassembly.active == 0u);
    assert(udas_reassembly_feed(&reassembly, fragment_start_2, sizeof(fragment_start_2), 5200u, &fragment_complete) == UDAS_OK);

    udas_reassembly_reset(&reassembly);
    assert(udas_reassembly_feed(&reassembly, fragment_bad_start, sizeof(fragment_bad_start), 600u, &fragment_complete) == UDAS_ERR_FRAGMENT);
    assert(udas_reassembly_feed(&reassembly, fragment_reserved_flags, sizeof(fragment_reserved_flags), 600u, &fragment_complete) == UDAS_ERR_FRAGMENT);
    assert(udas_reassembly_feed(&reassembly, fragment_zero_id, sizeof(fragment_zero_id), 600u, &fragment_complete) == UDAS_ERR_FRAGMENT);
    assert(udas_reassembly_feed(&reassembly, fragment_capacity_exceeded, sizeof(fragment_capacity_exceeded), 600u, &fragment_complete) == UDAS_ERR_FRAGMENT);
    assert(udas_reassembly_feed(&reassembly, fragment_wrong_end, sizeof(fragment_wrong_end), 600u, &fragment_complete) == UDAS_ERR_FRAGMENT);
    assert(udas_reassembly_feed(&reassembly, fragment_no_data, sizeof(fragment_no_data), 600u, &fragment_complete) == UDAS_ERR_FRAGMENT);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 605u, &fragment_complete) == UDAS_OK);
    assert(udas_reassembly_feed(&reassembly, fragment_jump_id, sizeof(fragment_jump_id), 600u, &fragment_complete) == UDAS_OK && fragment_complete == 0);
    assert(udas_reassembly_feed(&reassembly, fragment_end_3, sizeof(fragment_end_3), 610u, &fragment_complete) == UDAS_OK && fragment_complete == 1);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 620u, &fragment_complete) == UDAS_ERR_FRAGMENT);

    udas_reassembly_reset(&reassembly);
    reassembly.expected_transfer_id = 0xFFFFu;
    assert(udas_reassembly_feed(&reassembly, fragment_id_ffff, sizeof(fragment_id_ffff), 700u, &fragment_complete) == UDAS_OK && fragment_complete == 1);
    assert(reassembly.expected_transfer_id == 0u);
    assert(udas_reassembly_feed(&reassembly, fragment_start_1, sizeof(fragment_start_1), 710u, &fragment_complete) == UDAS_ERR_FRAGMENT);
    return 0;
}
