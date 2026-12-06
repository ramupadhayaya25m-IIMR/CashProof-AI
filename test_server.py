import unittest, time
from unittest.mock import patch
import server
class ServerTests(unittest.TestCase):
 def test_async_refresh_and_cooldown(self):
  from tempfile import TemporaryDirectory
  from pathlib import Path
  with TemporaryDirectory() as root, patch.object(server,'ROOT',Path(root)), patch.object(server,'STATE',{'status':'seed'}), patch.object(server,'refresh',return_value=[{'status':'retrieved'}]*4), patch.object(server,'refresh_quarters',return_value=[{'status':'retrieved'}]*4), patch.object(server,'refresh_market',return_value={'status':'retrieved'}), patch.object(server,'discover',return_value={'candidates':[]}), patch.object(server,'adopt_discovered',return_value=[]):
   server.start_refresh()
   for _ in range(100):
    if not server.status().get('running'):break
    time.sleep(.01)
   result=server.status(); self.assertEqual(result['verified_filing_retrievals'],8);self.assertTrue(result['market_retrieved']);self.assertFalse(result['running']);self.assertIn('cooldown',server.start_refresh()['message'])
if __name__=='__main__':unittest.main()
