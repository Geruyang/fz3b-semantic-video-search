import io
import unittest

from PIL import Image
from vision_app.upload_source import UploadSource


class UploadSourceContract(unittest.TestCase):
    def setUp(self):
        stream = io.BytesIO()
        Image.new('RGB', (32, 24), 'green').save(stream, 'JPEG')
        self.jpeg = stream.getvalue()

    @staticmethod
    def metadata(frame_id, timestamp):
        return dict(frame_id=frame_id, video_time_s=timestamp, width=32, height=24)

    def test_order_extent_backpressure_and_eof(self):
        job = UploadSource('job', capacity=2)
        job.put(self.metadata(0, 0.0), self.jpeg)
        with self.assertRaisesRegex(ValueError, 'consecutive'):
            job.put(self.metadata(2, .1), self.jpeg)
        job.put(self.metadata(1, .1), self.jpeg)
        with self.assertRaisesRegex(ValueError, 'queue full'):
            job.put(self.metadata(2, .2), self.jpeg)
        frame = job.take(.01)
        self.assertEqual(frame['frame_id'], 0)
        job.push_back(frame)
        self.assertEqual(job.take(.01)['frame_id'], 0)
        self.assertEqual(job.take(.01)['frame_id'], 1)
        job.finish(2)
        self.assertIsNone(job.take(.01))
        self.assertTrue(job.exhausted)

    def test_rejects_nan_and_cancellation(self):
        job = UploadSource('job')
        with self.assertRaisesRegex(ValueError, 'timestamp'):
            job.put(self.metadata(0, float('nan')), self.jpeg)
        job.cancel()
        with self.assertRaisesRegex(ValueError, 'closed'):
            job.put(self.metadata(0, 0), self.jpeg)

    def test_upload_rejects_padding_and_truncation_without_spending_credit(self):
        job = UploadSource('job', capacity=1)
        for invalid in (self.jpeg + b'\x00' * 6, self.jpeg[:-2]):
            with self.subTest(size=len(invalid)), self.assertRaisesRegex(ValueError, 'markers'):
                job.put(self.metadata(0, 0), invalid)
        job.put(self.metadata(0, 0), self.jpeg)
        self.assertEqual(job.take(.01)['jpeg'], self.jpeg)
