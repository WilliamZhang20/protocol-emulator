"""Checks the byte-level I3C ENTDAA reference semantics."""

import unittest

from peers.i3c_model import I3cDevice, address_byte, arbitration_order, decode_address_byte, entdaa, identity_bytes


class EntdaaTests(unittest.TestCase):
    def test_pid_arbitration_and_assignment(self):
        slow = I3cDevice(0x123456789ABC, 0x07, 0x44)
        fast = I3cDevice(0x000000000001, 0x00, 0x00)
        assigned = entdaa([slow, fast], [0x22, 0x23])
        self.assertEqual([row[0] for row in assigned], [fast.identity, slow.identity])
        self.assertEqual([row[1] for row in assigned], [0x22, 0x23])
        self.assertEqual([row[2] for row in assigned], [0x44, 0x47])
        self.assertEqual(fast.dynamic_address, 0x22)
        self.assertEqual(slow.dynamic_address, 0x23)

    def test_assigned_targets_are_not_reassigned(self):
        device = I3cDevice(0x102030405060, 1, 2, dynamic_address=0x30)
        self.assertEqual(entdaa([device], []), [])
        self.assertEqual(device.dynamic_address, 0x30)

    def test_duplicate_and_reserved_address_rejected(self):
        a = I3cDevice(1, 0, 0, dynamic_address=0x20)
        b = I3cDevice(2, 0, 0)
        with self.assertRaisesRegex(ValueError, "already assigned"):
            entdaa([a, b], [0x20])
        with self.assertRaisesRegex(ValueError, "invalid I3C dynamic address"):
            entdaa([b], [0x7E])

    def test_missing_assignment_rejected(self):
        with self.assertRaisesRegex(ValueError, "one dynamic address"):
            entdaa([I3cDevice(1, 0, 0), I3cDevice(2, 0, 0)], [0x20])

    def test_duplicate_identity_rejected(self):
        with self.assertRaisesRegex(ValueError, "identities must be unique"):
            entdaa([I3cDevice(1, 0, 0), I3cDevice(1, 0, 0)], [0x20, 0x21])

    def test_wire_encoding_helpers(self):
        self.assertEqual(identity_bytes(0x123456789ABC, 7, 0x44), bytes.fromhex("123456789abc0744"))
        self.assertEqual(address_byte(0x22), 0x44)
        self.assertEqual(arbitration_order([b"\x02" * 8, b"\x01" * 8]), [b"\x01" * 8, b"\x02" * 8])

    def test_address_byte_rejects_bad_parity_and_reserved_addresses(self):
        self.assertEqual(decode_address_byte(address_byte(0x22)), 0x22)
        with self.assertRaisesRegex(ValueError, "bad I3C address parity"):
            decode_address_byte(address_byte(0x22) ^ 1)
        with self.assertRaisesRegex(ValueError, "invalid I3C dynamic address"):
            decode_address_byte(address_byte(0x7E))


if __name__ == "__main__":
    unittest.main()
