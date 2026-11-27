"""
tests/test_smart_campus.py
-----------------------------------------------------------------------
Unit tests for every module (no UI needed).
Run:  python -m unittest      (from the SmartCampusAI folder)
-----------------------------------------------------------------------
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import preprocessing                                                       # noqa: E402
from csp_scheduler import CampusScheduler, solve_exam_schedule             # noqa: E402
from knowledge_base import KnowledgeBaseError, build_campus_knowledge_base  # noqa: E402
from router import PIPELINES, SmartCampusSystem                            # noqa: E402
from search_navigation import ALL_ALGORITHMS, compare_algorithms, find_route, get_campus_graph  # noqa: E402


class PreprocessingTests(unittest.TestCase):
    """
    Class: PreprocessingTests
    Purpose: Input validation and normalisation.
    """

    def test_aliases_and_locations_are_normalised(self):
        """
        Function: test_aliases_and_locations_are_normalised
        Purpose : 'nav' and 'ai lab' become canonical names.
        """
        request = preprocessing.validate_request({"user_id": "ali", "role": "student", "request_type": "nav",
                                                  "source": "main gate", "destination": "ai lab"},
                                                 get_campus_graph().nodes)
        self.assertEqual((request["request_type"], request["user_id"], request["destination"]),
                         ("Navigation_Only", "Ali", "AI_Lab"))

    def test_invalid_values_raise(self):
        """
        Function: test_invalid_values_raise
        Purpose : Out-of-range and missing values are rejected.
        """
        bad_requests = [{"user_id": "Ali", "role": "Student"},
                        {"user_id": "Ali", "role": "Student", "request_type": "urgent", "source": "Hostel",
                         "service_type": "Medical", "severity": 9, "time_sensitivity": 1, "crowd_level": 1},
                        {"user_id": "9x", "role": "Student", "request_type": "nav", "source": "Hostel",
                         "destination": "AI_Lab"}]
        for raw in bad_requests:
            with self.assertRaises(preprocessing.RequestValidationError):
                preprocessing.validate_request(raw, get_campus_graph().nodes)


class SearchTests(unittest.TestCase):
    """
    Class: SearchTests
    Purpose: AIMA search on the campus graph.
    """

    def test_a_star_is_optimal_and_expands_less_than_ucs(self):
        """
        Function: test_a_star_is_optimal_and_expands_less_than_ucs
        Purpose : A* must find the UCS cost with no more expansions.
        """
        a_star = find_route("Main_Gate", "AI_Lab", "distance")
        ucs = find_route("Main_Gate", "AI_Lab", "distance_no_heuristic")
        self.assertEqual(a_star["cost"], ucs["cost"])
        self.assertLessEqual(a_star["nodes_expanded"], ucs["nodes_expanded"])

    def test_every_algorithm_runs(self):
        """
        Function: test_every_algorithm_runs
        Purpose : All nine AIMA algorithms return a result.
        """
        results = compare_algorithms("Hostel", "Seminar_Room", ALL_ALGORITHMS)
        self.assertEqual(len(results), len(ALL_ALGORITHMS))
        self.assertTrue(all(r["found"] for r in results if r["algorithm"] != "DLS"))


class LogicTests(unittest.TestCase):
    """
    Class: LogicTests
    Purpose: AIMA FolKB reasoning.
    """

    def test_diagram_rules(self):
        """
        Function: test_diagram_rules
        Purpose : R1-R4 from the FOL diagram give the expected results.
        """
        kb = build_campus_knowledge_base()
        self.assertTrue(kb.ask("Eligible(Ali, AI)")["entailed"])
        self.assertTrue(kb.ask("UsesLab(DrKhan, Lab1)")["entailed"])
        self.assertTrue(kb.ask("UsesLab(Ali, Lab1)")["entailed"])
        result = kb.ask("Eligible(Sara, AI)")
        self.assertFalse(result["entailed"])
        self.assertIn("Completed(Sara, ProgrammingFundamentals)", result["missing"][0])

    def test_tell_changes_the_answer_and_bad_facts_fail(self):
        """
        Function: test_tell_changes_the_answer_and_bad_facts_fail
        Purpose : TELL makes Sara eligible; malformed facts raise.
        """
        kb = build_campus_knowledge_base()
        kb.tell_fact("Completed(Sara, ProgrammingFundamentals)")
        self.assertTrue(kb.ask("Eligible(Sara, AI)")["entailed"])
        for bad in ("Student(x)", "student(Ali)", "Eligible(Ali"):
            with self.assertRaises(KnowledgeBaseError):
                kb.tell_fact(bad)


class CspTests(unittest.TestCase):
    """
    Class: CspTests
    Purpose: AIMA CSP scheduling.
    """

    def test_exam_timetable_satisfies_all_constraints(self):
        """
        Function: test_exam_timetable_satisfies_all_constraints
        Purpose : No violated constraint, G4 before G3.
        """
        result = solve_exam_schedule()
        self.assertEqual(result["violations"], [])
        slots = {group: value[0] for group, value in result["solution"].items()}
        self.assertLess(slots["G4"], slots["G3"])

    def test_impossible_booking_is_reported(self):
        """
        Function: test_impossible_booking_is_reported
        Purpose : Too large a group gives success=False with a reason.
        """
        result = CampusScheduler().schedule_request("Ali", "ExamHall", 500)
        self.assertFalse(result["success"])
        self.assertTrue(result["reasons"])


class PipelineTests(unittest.TestCase):
    """
    Class: PipelineTests
    Purpose: End-to-end routing.
    """

    @classmethod
    def setUpClass(cls):
        """
        Function: setUpClass
        Purpose : One system for all pipeline tests.
        """
        cls.system = SmartCampusSystem()

    def test_full_service_runs_every_module(self):
        """
        Function: test_full_service_runs_every_module
        Purpose : ANN -> Logic -> CSP -> Search in order.
        """
        response = self.system.process_request({
            "user_id": "Ali", "role": "Student", "request_type": "Full_Service_Request", "source": "Main_Gate",
            "resource_type": "ComputerLab", "group_size": 10, "severity": 3, "time_sensitivity": 3,
            "crowd_level": 2})
        self.assertEqual(response["status"], "APPROVED")
        self.assertEqual(response["modules_run"], PIPELINES["Full_Service_Request"])

    def test_logic_rejection_stops_before_csp(self):
        """
        Function: test_logic_rejection_stops_before_csp
        Purpose : A student cannot book a seminar room - CSP never runs.
        """
        response = self.system.process_request({"user_id": "Fatima", "role": "Student",
                                                "request_type": "booking", "resource_type": "SeminarRoom",
                                                "group_size": 20})
        self.assertEqual(response["status"], "REJECTED")
        self.assertNotIn("CSP", response["modules_run"])

    def test_invalid_input_never_crashes(self):
        """
        Function: test_invalid_input_never_crashes
        Purpose : Garbage input becomes an INVALID response.
        """
        for raw in ({}, {"request_type": "teleport"}, "not a dict"):
            self.assertEqual(self.system.process_request(raw)["status"], "INVALID")


if __name__ == "__main__":
    unittest.main()
