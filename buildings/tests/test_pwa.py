import json

from django.test import TestCase, override_settings


class PwaTests(TestCase):
    def test_manifest(self):
        r = self.client.get("/manifest.webmanifest")
        m = json.loads(r.content)
        self.assertEqual(m["dir"], "rtl")
        self.assertEqual(m["display"], "standalone")
        self.assertTrue(any(i["purpose"] == "maskable" for i in m["icons"]))

    def test_service_worker_does_not_cache_pages(self):
        r = self.client.get("/sw.js")
        body = r.content.decode()
        self.assertIn('req.mode === "navigate"', body)
        self.assertNotIn("/me/", body)
        self.assertEqual(r["Service-Worker-Allowed"], "/")

    @override_settings(ANDROID_PACKAGE="ir.example.app", ANDROID_CERT_SHA256=["AA:BB"])
    def test_assetlinks(self):
        data = json.loads(self.client.get("/.well-known/assetlinks.json").content)
        self.assertEqual(data[0]["target"]["package_name"], "ir.example.app")
        self.assertEqual(data[0]["target"]["sha256_cert_fingerprints"], ["AA:BB"])

    def test_healthz(self):
        self.assertEqual(json.loads(self.client.get("/healthz").content)["status"], "ok")
