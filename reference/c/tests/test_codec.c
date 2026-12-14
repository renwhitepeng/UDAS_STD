#include "../src/udas_codec.h"
#include <assert.h>
#include <stdint.h>

int main(void) {
    const uint8_t event_empty[] = {0x01,0x03,0x00,0x0C,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00};
    const uint8_t bad_len[] = {0x01,0x01,0x00,0x0C,0x02,0x00,0x01,0x00,0x00,0x00,0x00,0x00,0x01,0x00,0x61};
    udas_message_view_t view;
    assert(udas_decode_message(event_empty, sizeof(event_empty), &view) == UDAS_OK);
    assert(view.message_type == UDAS_MSG_EVENT && view.transaction_id == 0u);
    assert(udas_decode_message(bad_len, sizeof(bad_len), &view) == UDAS_ERR_LENGTH);
    return 0;
}
