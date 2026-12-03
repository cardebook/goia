import unittest
from ring import normalize, frame, Decoder
class Tests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("06 00 00 00 00"),"+33600000000")
        self.assertEqual(normalize("+33700000000"),"+33700000000")
        for value in ("112","01 00 00 00 00","sip:evil","06\n00000000"):
            with self.assertRaises(ValueError): normalize(value)
    def test_frames(self):
        first={"event":True,"type":"CALL_RINGING"}
        second={"response":True,"ok":True,"data":"réponse"}
        both=frame(first)+frame(second)
        d=Decoder()
        out=[]
        for byte in both: out+=d.feed(bytes([byte]))
        self.assertEqual(out,[first,second])
    def test_bad_frame(self):
        with self.assertRaises(ValueError): Decoder().feed(b"2:{};")
if __name__=="__main__": unittest.main()
