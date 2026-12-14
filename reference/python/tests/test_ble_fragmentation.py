import unittest

from udas_sdk.ble_fragmentation import (
    END, START, FragmentError, FragmentReassembler, fragment_message,
)


class FragmentationTests(unittest.TestCase):
    def test_round_trip_default_att_mtu_and_large_mtu(self):
        message = bytes(range(256)) * 3
        for mtu in (23, 64, 247):
            packets = fragment_message(message, att_mtu=mtu, transfer_id=7)
            receiver = FragmentReassembler(max_logical_message=1024)
            result = None
            for packet in packets:
                result = receiver.feed(packet) or result
            self.assertEqual(result, message)
            self.assertTrue(all(len(packet) <= mtu - 3 for packet in packets))

    def test_out_of_order_and_identical_duplicate_fragments(self):
        message = b"abcdefghijklmnopqrstuv"
        packets = fragment_message(message, att_mtu=23, transfer_id=3)
        receiver = FragmentReassembler()
        self.assertIsNone(receiver.feed(packets[1]))
        self.assertIsNone(receiver.feed(packets[1]))
        result = receiver.feed(packets[0])
        self.assertEqual(result, message)

    def test_conflicting_overlap_aborts_transfer(self):
        receiver = FragmentReassembler()
        packet = fragment_message(b"abcdefghijklmno", att_mtu=23, transfer_id=1)[0]
        receiver.feed(packet)
        conflict = bytearray(packet)
        conflict[-1] ^= 0xFF
        with self.assertRaisesRegex(FragmentError, "conflicting"):
            receiver.feed(conflict)
        self.assertIsNone(receiver.active_transfer_id)

    def test_rejects_bad_flags_ranges_and_reserved_id(self):
        receiver = FragmentReassembler()
        with self.assertRaises(FragmentError):
            receiver.feed(b"\x80\x01\x00\x01\x00\x00\x00x")
            receiver.feed(bytes([2, 1, 0, 1, 0, 1, 0, 120]))  # END fragment overruns Total Length
            receiver.feed(b"\\x02\\x01\\x00\\x01\\x00\\x01\\x00x")
            receiver.feed(bytes([3, 0, 0, 1, 0, 0, 0, 120]))  # reserved Transfer ID zero
            receiver.feed(b"\x03\x01\x00\x01\x00\x00\x00x")

    def test_transfer_ids_must_increase_and_cannot_be_reused(self):
        receiver = FragmentReassembler()
        packets = fragment_message(b"abcdefghijklmn", att_mtu=23, transfer_id=4)
        for packet in packets:
            result = receiver.feed(packet)
        self.assertEqual(result, b"abcdefghijklmn")
        with self.assertRaisesRegex(FragmentError, "consumed"):
            receiver.feed(packets[0])
        with self.assertRaisesRegex(FragmentError, "regressing"):
            receiver.feed(fragment_message(b"abcdefghijklmno", att_mtu=23, transfer_id=3)[0])

    def test_timeout_discards_partial_and_consumes_id(self):
        now = [0.0]
        receiver = FragmentReassembler(timeout=1.0, clock=lambda: now[0])
        packet = fragment_message(b"abcdefghijklmn", att_mtu=23, transfer_id=9)[0]
        receiver.feed(packet)
        now[0] = 1.1
        self.assertTrue(receiver.expire())
        with self.assertRaisesRegex(FragmentError, "consumed"):
            receiver.feed(packet)
        newer = fragment_message(b"abcdefghijklmno", att_mtu=23, transfer_id=10)
        result = None
        for item in newer:
            result = receiver.feed(item) or result
        self.assertEqual(result, b"abcdefghijklmno")

    def test_disconnect_reset_allows_new_session_id_sequence(self):
        receiver = FragmentReassembler()
        receiver.feed(fragment_message(b"abcdefghijklmn", att_mtu=23, transfer_id=100)[0])
        receiver.reset()
        packets = fragment_message(b"abcdefghijklmno", att_mtu=23, transfer_id=1)
        result = None
        for packet in packets:
            result = receiver.feed(packet) or result
        self.assertEqual(result, b"abcdefghijklmno")

    def test_sender_rejects_invalid_mtu_and_transfer_id(self):
        with self.assertRaises(FragmentError):
            fragment_message(b"x", att_mtu=22, transfer_id=1)
        with self.assertRaises(FragmentError):
            fragment_message(b"x", att_mtu=23, transfer_id=0)


if __name__ == "__main__":
    unittest.main()
