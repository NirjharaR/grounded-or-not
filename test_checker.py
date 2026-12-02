import unittest

from checker import ClaimResult, check_answer


class CheckerTests(unittest.TestCase):
    def check_claim(self, policy: str, answer: str, verdict: str) -> ClaimResult:
        results = check_answer(policy, answer)
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result["claim"], answer)
        self.assertEqual(result["verdict"], verdict)
        self.assertTrue(result["explanation"])
        return result

    def test_fully_supported_across_passages(self) -> None:
        first = "Members may reserve booths for 2 hours."
        second = "Members must wear headphones."
        result = self.check_claim(
            f"{first}\n{second}",
            "Members can reserve booths for 2 hours and members must wear headphones.",
            "SUPPORTED",
        )
        self.assertEqual(result["evidence"], [first, second])

    def test_unrelated_claim(self) -> None:
        result = self.check_claim(
            "Members may reserve booths.", "Visitors may adopt kittens.", "UNSUPPORTED"
        )
        self.assertEqual(result["evidence"], [])

    def test_high_overlap_with_changed_action(self) -> None:
        policy = "Members may borrow lanterns from the festival office."
        result = self.check_claim(
            policy, "Members may buy lanterns from the festival office.", "UNSUPPORTED"
        )
        self.assertEqual(result["evidence"], [policy])

    def test_partial_support(self) -> None:
        policy = "Members may reserve booths."
        result = self.check_claim(
            policy, "Members may reserve booths but members may borrow cameras.",
            "PARTIALLY_SUPPORTED",
        )
        self.assertEqual(result["evidence"], [policy])

    def test_number_mismatch(self) -> None:
        policy = "Members may reserve booths for 2 hours."
        result = self.check_claim(
            policy, "Members may reserve booths for 3 hours.", "UNSUPPORTED"
        )
        self.assertIn("different number", result["explanation"])
        self.assertEqual(result["evidence"], [policy])

    def test_negation_overrides_matching_passage(self) -> None:
        positive = "Visitors may photograph displays."
        negative = "Visitors may not photograph displays."
        result = self.check_claim(f"{positive}\n{negative}", positive, "UNSUPPORTED")
        self.assertEqual(result["evidence"], [negative])
        self.assertIn("opposite", result["explanation"])

    def test_contradicted_component_prevents_partial_support(self) -> None:
        self.check_claim(
            "Visitors may borrow lanterns. Visitors may not take batteries.",
            "Visitors may borrow lanterns and visitors may take batteries.",
            "UNSUPPORTED",
        )

    def test_omitted_mandatory_condition(self) -> None:
        policy = "Unused products may be returned within 30 days."
        for answer in (
            "All products can be returned within 30 days.",
            "Products can be returned within 30 days.",
        ):
            with self.subTest(answer=answer):
                result = self.check_claim(policy, answer, "UNSUPPORTED")
                self.assertEqual(result["evidence"], [policy])

    def test_separate_mandatory_condition(self) -> None:
        permission = "Products may be returned within 30 days."
        condition = "Returns require a receipt."
        result = self.check_claim(
            f"{permission}\n{condition}", permission, "UNSUPPORTED"
        )
        self.assertEqual(result["evidence"], [permission, condition])

    def test_condition_stays_attached_to_compound_claim(self) -> None:
        self.check_claim(
            "Guests may park and guests may enter if they have a pass.",
            "Guests may park and guests may enter.", "UNSUPPORTED",
        )

    def test_evidence_preserves_full_policy_passage(self) -> None:
        policy = "Members may reserve booths and members must wear headphones."
        result = self.check_claim(policy, "Members may reserve booths.", "SUPPORTED")
        self.assertEqual(result["evidence"], [policy])


    def test_fronted_duration(self) -> None:
        self.check_claim(
            "Guests may hold lockers for 2 hours.",
            "For 2 hours, guests may hold lockers.",
            "SUPPORTED",
        )

    def test_compound_factual_clauses(self) -> None:
        self.check_claim(
            "The gates are open. Members receive badges.",
            "The gates are open and members receive badges.",
            "SUPPORTED",
        )

    def test_restrictions_for_other_scopes(self) -> None:
        for permission, restriction in (
            ("Members may borrow lanterns.", "Visitors must borrow lanterns only with a guide."),
            ("Members may borrow lanterns.", "Members must borrow radios only with a guide."),
            ("Books may be returned.", "Electronics returns require a receipt."),
        ):
            with self.subTest(restriction=restriction):
                result = self.check_claim(
                    f"{permission}\n{restriction}", permission, "SUPPORTED"
                )
                self.assertEqual(result["evidence"], [permission])

    def test_number_mismatch_with_fronted_duration(self) -> None:
        policy = "Guests may hold lockers for 2 hours."
        result = self.check_claim(
            policy, "For 3 hours, guests may hold lockers.", "UNSUPPORTED"
        )
        self.assertIn("different number", result["explanation"])
        self.assertEqual(result["evidence"], [policy])

    def test_same_scope_restriction_is_cited(self) -> None:
        permission = "Members may borrow lanterns."
        restriction = "Members may borrow lanterns only with a guide."
        result = self.check_claim(
            f"{permission}\n{restriction}", permission, "UNSUPPORTED"
        )
        self.assertEqual(result["evidence"], [permission, restriction])

    def test_coordinated_subject_stays_together(self) -> None:
        self.check_claim(
            "Staff are eligible.",
            "Visitors and staff are eligible.",
            "UNSUPPORTED",
        )

    def test_different_units_do_not_count_as_numerical_conflict(self) -> None:
        result = self.check_claim(
            "Guests may hold lockers for 2 hours.",
            "For 120 minutes, guests may hold lockers.",
            "UNSUPPORTED",
        )
        self.assertNotIn("different number", result["explanation"])


if __name__ == "__main__":
    unittest.main()
