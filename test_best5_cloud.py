"""Protect durable state restoration against omissions, corruption and unsafe paths."""
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from ci.best5_cloud import REQUIRED, allowed, digest, unpack

class CloudStateTests(unittest.TestCase):
    def archive(self,path,extra=None,corrupt=False):
        files={name:b'canonical state' for name in REQUIRED}
        if extra:files[extra]=b'forbidden'
        manifest={'schema':1,'as_of':'2026-11-11','engine_fingerprint':'fixture',
                  'files':{name:digest(data) for name,data in files.items()}}
        with tarfile.open(path,'w:gz') as archive:
            for name,data in [('best5-state-manifest.json',json.dumps(manifest).encode()),*files.items()]:
                if corrupt and name=='results/daily_update_state.json':data=b'changed'
                info=tarfile.TarInfo(name);info.size=len(data);archive.addfile(info,io.BytesIO(data))

    def test_valid_state_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'state.tar.gz';self.archive(path)
            result=unpack(path,root,verify_engine=False)
            self.assertEqual(result['as_of'],'2026-11-11')
            self.assertEqual((root/'results/daily_update_state.json').read_bytes(),b'canonical state')

    def test_corruption_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'state.tar.gz';self.archive(path,corrupt=True)
            with self.assertRaisesRegex(ValueError,'checksum'):unpack(path,root,verify_engine=False)
            self.assertFalse((root/'results').exists())

    def test_traversal_and_personal_book_rejected(self):
        self.assertFalse(allowed('../cache/prices/secret_1d_10y.parquet'))
        self.assertFalse(allowed('cache/yfinance/cookies.db'))
        self.assertFalse(allowed('results/personal_book.json'))
        for extra in ['../escape','results/personal_book.json']:
            with self.subTest(extra=extra),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);path=root/'state.tar.gz';self.archive(path,extra=extra)
                with self.assertRaisesRegex(ValueError,'Unsafe'):unpack(path,root,verify_engine=False)
                self.assertFalse((root/'results').exists())

if __name__=='__main__':unittest.main()
