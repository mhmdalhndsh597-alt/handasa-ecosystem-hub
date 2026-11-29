import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ecosystem_sdk import EcosystemClient
from grants_manager import build_grant, main
from trending_scanner import configured_platforms, scan, scan_github, scan_gitlab, scan_huggingface


class EcosystemTests(unittest.TestCase):
    def test_grant_requires_review_and_multisig(self):
        proposal = build_grant({"full_name": "x/y"}, Decimal("1000"), ["audit"])
        self.assertEqual(proposal["status"], "pending_review")
        self.assertFalse(proposal["payout_enabled"])
        self.assertTrue(proposal["requires_multisig_approval"])

    def test_sdk_is_read_only(self):
        request = EcosystemClient("https://api.example", "runtime-secret").build_metrics_request("demo")
        self.assertEqual(request["method"], "GET")
        self.assertTrue(request["read_only"])
        self.assertNotIn("runtime-secret", str(request))
        self.assertNotIn("<from-secret-store>", request["headers"]["X-Api-Key"] if request["headers"] else "")

    def test_grant_rejects_zero(self):
        with self.assertRaises(ValueError):
            build_grant({}, Decimal("0"), ["audit"])

    def test_missing_grant_amount_skips_without_creating_proposal(self):
        with TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "proposal.json"
            with patch.dict("os.environ", {"GRANT_AMOUNT_USD": "", "GRANT_OUTPUT": str(output)}):
                self.assertEqual(main(), 0)
            self.assertFalse(output.exists())

    def test_platform_configuration_defaults_and_validates(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(configured_platforms(), ("github", "gitlab", "huggingface"))
        with patch.dict("os.environ", {"PLATFORMS": "gitlab,github,gitlab"}):
            self.assertEqual(configured_platforms(), ("gitlab", "github"))
        with patch.dict("os.environ", {"PLATFORMS": "bitbucket"}):
            with self.assertRaises(ValueError):
                configured_platforms()

    @patch("trending_scanner.github_get")
    def test_github_results_are_normalized(self, github_get):
        github_get.return_value = {"items": [{
            "full_name": "org/repo", "html_url": "https://github.com/org/repo",
            "description": "demo", "stargazers_count": 4, "forks_count": 2,
            "language": "Python", "pushed_at": "2026-01-01T00:00:00Z",
            "license": {"spdx_id": "MIT"},
        }]}
        results = scan_github(1)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(item["source"] == "github" for item in results))
        self.assertEqual(results[0]["stars"], 4)

    @patch("trending_scanner.get_json")
    def test_gitlab_and_huggingface_results_are_normalized(self, get_json):
        gitlab_response = [{"path_with_namespace": "group/project", "web_url": "https://gitlab.com/group/project",
                            "description": "gitlab", "star_count": 3, "forks_count": 1,
                            "last_activity_at": "2026-01-01T00:00:00Z", "license": {"key": "mit"}}]
        huggingface_response = [{"id": "org/model", "downloads": 100, "likes": 8,
                                 "lastModified": "2026-01-01T00:00:00Z"}]
        get_json.side_effect = [gitlab_response] * 3 + [huggingface_response] * 3
        gitlab = scan_gitlab(1)
        huggingface = scan_huggingface(1)
        self.assertEqual(gitlab[0]["source"], "gitlab")
        self.assertEqual(huggingface[0]["source"], "huggingface")
        self.assertEqual(huggingface[0]["downloads"], 100)
        self.assertEqual(huggingface[0]["likes"], 8)

    def test_scan_keeps_partial_results_when_one_source_fails(self):
        with patch("trending_scanner.scan_github", return_value=[{"source": "github", "full_name": "a/b", "stars": 1}]), \
             patch("trending_scanner.scan_gitlab", side_effect=OSError("rate limited")), \
             patch("trending_scanner.scan_huggingface", return_value=[]):
            result = scan(1, ("github", "gitlab", "huggingface"))
        self.assertEqual(result["projects"][0]["full_name"], "a/b")
        self.assertIn("gitlab", result["source_errors"])


if __name__ == "__main__":
    unittest.main()
