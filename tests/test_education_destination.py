import unittest
from launcher import education_destination

class EducationDestination(unittest.TestCase):
    def test_local_and_https(self):
        for u in ("http://127.0.0.1:21110/education-session","http://localhost:21110/education-session","https://school.example/education-session"):
            self.assertEqual(education_destination(u),u)
    def test_refuses_untrusted_routes(self):
        for u in ("https://school.example/education-session?user=x","https://a@school.example/education-session","http://school.example/education-session","https://school.example/education-session#id","https://school.example/other","https://school.example:99999/education-session","https://school.example/education-session\n"):
            with self.subTest(url=u), self.assertRaises(ValueError):education_destination(u)
