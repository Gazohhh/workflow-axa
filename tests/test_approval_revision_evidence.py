"""Exercise approval of a revision against the actual parent conversation."""
from test_approval_hook import ApprovalHookCase, InProcessMixin, OFFER, offers


class RevisionEvidence(InProcessMixin, ApprovalHookCase):
    def revision(self):
        return offers.revise(self.folder, 1, {**OFFER, "paths": [*OFFER["paths"], "README.md"]})

    def test_a_fabricated_approval_cache_cannot_justify_a_short_presentation(self):
        offers.approve(self.folder, 1, "s-now", "invented", "made-up")
        rows = self.presented(offer=self.revision())
        rows.owner("approve")
        self.denied(rows, "--full")

    def test_approved_changes_survive_resume_but_require_original_evidence(self):
        rows = self.presented()
        rows.owner("approve")
        self.allowed(rows)
        revision = self.revision()
        self.assertEqual(6, revision["presentation_format"])
        self.presented(rows, revision)
        rows.owner("approve")
        self.allowed(rows)
        self.allowed(self.resumed(), path=self.sessions / "second.jsonl")
        missing = self.presented(offer=revision)
        missing.owner("approve")
        self.denied(missing, "fresh full offer")
        offers.revoke(self.folder, revision["id"])
        full = offers.create(self.folder, revision["canonical"])
        self.assertIn("src/vat.ts", offers.presentation(full, self.folder))
        self.presented(missing, full)
        self.denied(missing, "needs an approved offer")
        missing.owner("approve")
        self.allowed(missing)

    def test_bounded_supporting_files_do_not_open_sibling_areas(self):
        offer = offers.create(self.folder, {"behaviour": "Update VAT and tests",
                                            "paths": ["src/vat.ts", "tests/vat/", "README.md"]})
        rows = self.presented(offer=offer)
        rows.owner("approve")
        for path in ("tests/vat/rounding.test.ts", "README.md", "src/vat.ts"):
            self.allowed(rows, data={"file_path": str(self.repo / path)})
        self.denied(rows, "needs an approved offer", data={"file_path": str(self.repo / "tests/auth/login.ts")})
