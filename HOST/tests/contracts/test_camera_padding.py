import io
import threading
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from vision_app import camera


class CameraPaddingContract(unittest.TestCase):
    def setUp(self):
        stream = io.BytesIO()
        Image.new('RGB', (32, 24), 'red').save(stream, 'JPEG')
        self.jpeg = stream.getvalue()

    def capture(self, payload):
        slot = Mock()
        device = camera.Camera(slot, threading.Event(), 'helper', 'device', 32, 24)
        header = camera.CAM_HEADER.pack(0x43414D31, len(payload), 1, 0, 123)
        reads = [header, payload, InterruptedError('stop after one frame')]
        with patch.object(camera.subprocess, 'Popen'), patch.object(device, '_exact', side_effect=reads):
            device.run()
        self.assertIsNone(device.error)
        slot.publish.assert_called_once()
        return slot.publish.call_args[0][0]['jpeg']

    def test_camera_preserves_jpeg_and_removes_uvc_padding_before_decode(self):
        for count in (0, 1, 6):
            with self.subTest(padding=count):
                frame = self.capture(self.jpeg + b'\x00' * count)
                self.assertEqual(frame, self.jpeg)
                tensor = camera.preprocess_jpeg(frame)
                self.assertEqual(tensor.shape, (1, 3, 256, 256))
                self.assertGreater(tensor[0, 0].mean(), .95)

    def test_camera_does_not_repair_truncation_or_discard_nonzero_trailers(self):
        for damaged in (self.jpeg[:-2], self.jpeg + b'junk'):
            with self.subTest(size=len(damaged)):
                frame = self.capture(damaged + b'\x00')
                with self.assertRaisesRegex(ValueError, 'markers'):
                    camera.preprocess_jpeg(frame)
