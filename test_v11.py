import unittest
from core.database import init_db
from core.engine import _format_for, _capabilities
class V11Tests(unittest.TestCase):
    def test_format_2k_is_exact(self):
        fmt=_format_for('video','1440')
        self.assertIn('[height=1440]',fmt)
        self.assertNotIn('height<=1440',fmt)
    def test_format_fps_is_exact(self):
        fmt=_format_for('video','1440','120')
        self.assertIn('[height=1440][fps=120]',fmt)
        self.assertNotIn('fps<=120',fmt)
    def test_audio(self): self.assertIn('acodec!=none',_format_for('audio','best'))
    def test_capabilities_are_combined_by_resolution(self):
        fs=[{'height':1440,'fps':60,'vcodec':'avc1'},{'height':1080,'fps':120,'vcodec':'avc1'}]
        caps=_capabilities(fs)
        self.assertEqual(caps['qualities']['1440'],[60])
        self.assertEqual(caps['qualities']['1080'],[120])
if __name__=='__main__':unittest.main()

class TikTokPhotoTests(unittest.TestCase):
    def test_photo_url_detection(self):
        from core.tiktok import is_tiktok_photo_url
        self.assertTrue(is_tiktok_photo_url('https://www.tiktok.com/@demo/photo/123456789'))
        self.assertFalse(is_tiktok_photo_url('https://www.tiktok.com/@demo/video/123456789'))

    def test_photo_universal_data_parser(self):
        from core.tiktok import _extract_universal, _find_item
        import json
        payload = {'__DEFAULT_SCOPE__': {'webapp.video-detail': {'itemInfo': {'itemStruct': {
            'id': '123', 'desc': 'demo', 'author': {'uniqueId': 'demo'},
            'imagePost': {'images': [{'imageURL': {'urlList': ['https://p16.tiktokcdn.com/a.jpg']}}]},
            'music': {'playUrl': 'https://p16.tiktokcdn.com/a.m4a', 'title': 'sound'}
        }}}}}
        html = '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">' + json.dumps(payload) + '</script>'
        data = _extract_universal(html)
        item = _find_item(data)
        self.assertEqual(item['id'], '123')
        self.assertEqual(item['imagePost']['images'][0]['imageURL']['urlList'][0], 'https://p16.tiktokcdn.com/a.jpg')
