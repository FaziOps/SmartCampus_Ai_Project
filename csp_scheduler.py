"""
csp_scheduler.py
-----------------------------------------------------------------------
Module 3.5 - CSP Scheduler (built on AIMA csp.py)

Finds conflict-free assignments of (time slot, room) values to
variables while respecting domains and constraints.

AIMA pieces used:
  * CSP(variables, domains, neighbors, constraints)   problem definition
  * AC3                                               arc consistency
  * backtracking_search                               complete search
  * mrv / first_unassigned_variable                   variable ordering
  * lcv (+ a tie-break)  / unordered_domain_values    value ordering
  * forward_checking / mac / no_inference             inference
  * min_conflicts                                     local search (demo)

The CSP module NEVER runs before logical validation; the router calls it
only after the Logic / KB module has approved the request.
-----------------------------------------------------------------------
"""

import random
import time

import pandas as pd

import config
from aima_bridge import aima_csp


class SchedulingError(Exception):
    """Raised when the CSP is malformed or a booking request is invalid."""


class CampusCSP(aima_csp.CSP):
    """
    Class: CampusCSP
    Purpose: AIMA CSP whose binary constraints are stored in a table
             {(A, B): [(label, predicate), ...]}. It also counts
             backtracks (AIMA only counts assignments in nassigns).
    """

    def __init__(self, variables, domains):
        """
        Function: __init__
        Purpose : Check every variable has a domain and create the AIMA CSP
                  with an empty constraint table.
        """
        missing = [variable for variable in variables if variable not in domains]
        if missing:
            raise SchedulingError(f"Variables without a domain: {missing}")
        self.constraint_table = {}
        neighbours = {variable: [] for variable in variables}
        super().__init__(list(variables), {v: list(domains[v]) for v in variables},
                         neighbours, self.check_constraints)
        self.backtracks = 0

    def add_constraint(self, variable_a, variable_b, predicate, label):
        """
        Function: add_constraint
        Purpose : Add predicate(value_a, value_b); the reverse arc is stored
                  automatically and both become AIMA neighbours.
        """
        if variable_a not in self.domains or variable_b not in self.domains:
            raise SchedulingError(f"Unknown variable in constraint {variable_a}-{variable_b}")
        self.constraint_table.setdefault((variable_a, variable_b), []).append((label, predicate))
        self.constraint_table.setdefault((variable_b, variable_a), []).append(
            (label, lambda value_b, value_a, original=predicate: original(value_a, value_b)))
        if variable_b not in self.neighbors[variable_a]:
            self.neighbors[variable_a].append(variable_b)
            self.neighbors[variable_b].append(variable_a)

    def check_constraints(self, variable_a, value_a, variable_b, value_b):
        """
        Function: check_constraints
        Purpose : The AIMA constraint function f(A, a, B, b).
        """
        return all(predicate(value_a, value_b)
                   for _, predicate in self.constraint_table.get((variable_a, variable_b), []))

    def unassign(self, var, assignment):
        """
        Function: unassign
        Purpose : Count a backtrack, then let AIMA undo the assignment.
        """
        if var in assignment:
            self.backtracks += 1
        super().unassign(var, assignment)

    def violated_constraints(self, assignment):
        """
        Function: violated_constraints
        Purpose : List every constraint broken by a complete assignment
                  (empty list = valid solution).
        """
        violations = []
        for (variable_a, variable_b), constraint_list in self.constraint_table.items():
            if variable_a < variable_b:
                for label, predicate in constraint_list:
                    if not predicate(assignment[variable_a], assignment[variable_b]):
                        violations.append(f"{variable_a}-{variable_b}: {label}")
        return violations

    def constraint_edges(self):
        """
        Function: constraint_edges
        Purpose : Unique (A, B, [labels]) list used to draw the constraint graph.
        """
        return [(a, b, [label for label, _ in items])
                for (a, b), items in self.constraint_table.items() if a < b]


def solve_csp(csp, use_mrv=True, use_lcv=True, inference="forward_checking", use_ac3=True,
              value_preference=None, algorithm="backtracking", random_seed=config.RANDOM_SEED):
    """
    Function: solve_csp
    Purpose : Solve a CampusCSP with the chosen AIMA techniques.
    Inputs  : use_mrv / use_lcv / use_ac3 - switch heuristics on or off
              inference        - 'forward_checking', 'mac' or 'none'
              value_preference - optional function(var, value) used as a
                                 tie-break after LCV (e.g. preferred slot)
              algorithm        - 'backtracking' or 'min_conflicts'
    Returns : (solution dict or None, statistics dict)
    """
    random.seed(random_seed)                 # AIMA's mrv / min_conflicts break ties randomly
    csp.nassigns, csp.backtracks, csp.curr_domains = 0, 0, None
    started = time.perf_counter()
    statistics = {"ac3_pruned": 0, "ac3_consistent": True}

    if use_ac3 and algorithm == "backtracking":
        csp.support_pruning()
        before = sum(len(values) for values in csp.curr_domains.values())
        outcome = aima_csp.AC3(csp)
        consistent = outcome[0] if isinstance(outcome, tuple) else outcome
        statistics["ac3_pruned"] = before - sum(len(values) for values in csp.curr_domains.values())
        statistics["ac3_consistent"] = bool(consistent)
        if not consistent:
            statistics.update(assignments=0, backtracks=0, milliseconds=0.0)
            return None, statistics

    if algorithm == "min_conflicts":
        solution = aima_csp.min_conflicts(csp, max_steps=5000)
    else:
        def order_values(variable, assignment, problem):
            """
            Function: order_values
            Purpose : AIMA LCV ordering (values that rule out the fewest
                      neighbour values first) + the caller's tie-break.
            """
            def lost_values(value):
                """
                Function: lost_values
                Purpose : LCV score of one value (smaller is better).
                """
                if not use_lcv:
                    return 0
                if hasattr(problem, "count_lost_values"):
                    return problem.count_lost_values(variable, value, assignment)
                return problem.nconflicts(variable, value, assignment)
            return sorted(problem.choices(variable), key=lambda value: (
                lost_values(value), value_preference(variable, value) if value_preference else 0))

        inference_function = {"forward_checking": aima_csp.forward_checking,
                              "mac": aima_csp.mac, "none": aima_csp.no_inference}[inference]
        solution = aima_csp.backtracking_search(
            csp,
            select_unassigned_variable=aima_csp.mrv if use_mrv else aima_csp.first_unassigned_variable,
            order_domain_values=order_values,
            inference=inference_function)
    statistics.update(assignments=csp.nassigns, backtracks=csp.backtracks,
                      milliseconds=round((time.perf_counter() - started) * 1000, 2))
    return (dict(solution) if solution else None), statistics


# -------------------------------------------------------------------
# Value helpers: a value is a (slot, room) tuple
# -------------------------------------------------------------------
def slot_index(value):
    """
    Function: slot_index
    Purpose : Position of a value's time slot in config.TIME_SLOTS.
    """
    return config.TIME_SLOTS.index(value[0])


def different_slot(value_a, value_b):
    """
    Function: different_slot
    Purpose : Constraint - the two values must use different time slots.
    """
    return value_a[0] != value_b[0]


def different_slot_or_room(value_a, value_b):
    """
    Function: different_slot_or_room
    Purpose : Constraint - two activities may not share a room at the same time.
    """
    return value_a != value_b


def comes_before(value_a, value_b):
    """
    Function: comes_before
    Purpose : Precedence constraint - value_a's slot is earlier than value_b's.
    """
    return slot_index(value_a) < slot_index(value_b)


# -------------------------------------------------------------------
# The exam timetabling problem from the CSP diagram (G1..G6)
# -------------------------------------------------------------------
EXAM_GROUPS = {"G1": 45, "G2": 40, "G3": 55, "G4": 30, "G5": 50, "G6": 35}

EXAM_CONSTRAINT_EDGES = [
    ("G1", "G2", "!= (shared students)"),
    ("G1", "G4", "!= (shared students)"),
    ("G2", "G4", "!= (shared students)"),
    ("G3", "G5", "!= (shared students)"),
    ("G3", "G6", "!= (shared students)"),
    ("G5", "G6", "!= (shared students)"),
    ("G1", "G3", "!= examiner clash"),
    ("G2", "G5", "!= supervisor clash"),
]
EXAM_PRECEDENCE = [("G4", "G3", "< precedence")]


def exam_room_preference(_, value):
    """
    Function: exam_room_preference
    Purpose : Tie-break for exams - use real exam halls before the seminar
              hall (so it stays bookable), then the earliest slot.
    """
    room_info = config.ROOMS[value[1]]
    return (room_info["type"] != "ExamHall", slot_index(value), room_info["capacity"])


def build_exam_csp():
    """
    Function: build_exam_csp
    Purpose : Build the exam timetabling CSP from the project diagram.
              Variables G1-G6; values (slot, room) of exam-capable rooms
              with enough capacity (unary constraint); binary constraints
              from the diagram; no two groups in the same room and slot.
    Returns : CampusCSP
    """
    exam_rooms = [name for name, info in config.ROOMS.items()
                  if info["type"] in ("ExamHall", "SeminarRoom")]
    domains = {group: [(slot, room) for slot in config.TIME_SLOTS for room in exam_rooms
                       if config.ROOMS[room]["capacity"] >= size]
               for group, size in EXAM_GROUPS.items()}
    csp = CampusCSP(list(EXAM_GROUPS), domains)
    for group_a, group_b, label in EXAM_CONSTRAINT_EDGES:
        csp.add_constraint(group_a, group_b, different_slot, label)
    for group_a, group_b, label in EXAM_PRECEDENCE:
        csp.add_constraint(group_a, group_b, comes_before, label)
    groups = list(EXAM_GROUPS)
    for index, group_a in enumerate(groups):
        for group_b in groups[index + 1:]:
            csp.add_constraint(group_a, group_b, different_slot_or_room, "no room double-booking")
    return csp


def solve_exam_schedule(**solver_options):
    """
    Function: solve_exam_schedule
    Purpose : Solve the exam CSP and return the timetable as a pandas
              DataFrame plus statistics and a constraint check.
    Inputs  : solver_options - passed to solve_csp (use_mrv, use_lcv ...)
    """
    csp = build_exam_csp()
    solver_options.setdefault("value_preference", exam_room_preference)
    solution, statistics = solve_csp(csp, **solver_options)
    if solution is None:
        raise SchedulingError("The exam timetable has no feasible solution with these settings.")
    schedule = pd.DataFrame(
        [{"Group": group, "Students": EXAM_GROUPS[group], "Slot": value[0], "Room": value[1],
          "Building": config.ROOMS[value[1]]["building"]} for group, value in solution.items()]
    ).sort_values(["Slot", "Group"]).reset_index(drop=True)
    return {"schedule": schedule, "solution": solution, "statistics": statistics,
            "violations": csp.violated_constraints(solution), "csp": csp}


def compare_solver_configurations():
    """
    Function: compare_solver_configurations
    Purpose : Solve the exam CSP with different AIMA technique combinations
              so their effort can be compared (assignments, backtracks).
    Returns : pandas DataFrame, one row per configuration
    """
    configurations = [
        ("Plain backtracking", dict(use_mrv=False, use_lcv=False, inference="none", use_ac3=False)),
        ("+ MRV", dict(use_mrv=True, use_lcv=False, inference="none", use_ac3=False)),
        ("+ MRV + LCV", dict(use_mrv=True, use_lcv=True, inference="none", use_ac3=False)),
        ("+ MRV + LCV + FC", dict(use_mrv=True, use_lcv=True, inference="forward_checking", use_ac3=False)),
        ("AC-3 + MRV + LCV + FC", dict(use_mrv=True, use_lcv=True, inference="forward_checking", use_ac3=True)),
        ("AC-3 + MRV + LCV + MAC", dict(use_mrv=True, use_lcv=True, inference="mac", use_ac3=True)),
        ("Min-conflicts (local search)", dict(algorithm="min_conflicts")),
    ]
    rows = []
    for name, options in configurations:
        csp = build_exam_csp()
        solution, stats = solve_csp(csp, value_preference=exam_room_preference, **options)
        rows.append({"Configuration": name, "Solved": solution is not None,
                     "Assignments": stats["assignments"], "Backtracks": stats["backtracks"],
                     "AC-3 pruned": stats["ac3_pruned"], "Time (ms)": stats["milliseconds"],
                     "Violations": len(csp.violated_constraints(solution)) if solution else "-"})
    return pd.DataFrame(rows)


# -------------------------------------------------------------------
# Booking scheduler used by Booking_or_Scheduling / Full_Service requests
# -------------------------------------------------------------------
FIXED_BOOKINGS = [
    (("09:00-10:30", "Lab1"), "AI Lab class (DrKhan)"),
    (("09:00-10:30", "Study_Room_L1"), "Reading group"),
    (("11:00-12:30", "Meeting_Room_A"), "Admin meeting"),
]


class CampusScheduler:
    """
    Class: CampusScheduler
    Purpose: Keep track of occupied (slot, room) pairs and assign new
             booking requests by solving an AIMA CSP.
    """

    def __init__(self):
        """
        Function: __init__
        Purpose : Start from the solved exam timetable plus fixed bookings.
        """
        self.reset()

    def reset(self):
        """
        Function: reset
        Purpose : Remove every user booking (keep exams and fixed bookings).
        """
        self.occupied = {}                   # (slot, room) -> booked_by
        self.booking_kind = {}               # (slot, room) -> 'exam' | 'fixed' | 'user'
        for group, value in solve_exam_schedule()["solution"].items():
            self.occupied[value], self.booking_kind[value] = f"Exam {group}", "exam"
        for value, owner in FIXED_BOOKINGS:
            if value not in self.occupied:
                self.occupied[value], self.booking_kind[value] = owner, "fixed"

    def booking_table(self):
        """
        Function: booking_table
        Purpose : All current bookings as a pandas DataFrame.
        """
        rows = [{"Slot": slot, "Room": room, "Booked_By": owner, "Kind": self.booking_kind[(slot, room)]}
                for (slot, room), owner in self.occupied.items()]
        return pd.DataFrame(rows).sort_values(["Slot", "Room"]).reset_index(drop=True)

    def cancel(self, slot, room):
        """
        Function: cancel
        Purpose : Cancel a user booking (exams and fixed bookings stay).
        """
        key = (slot, room)
        if self.booking_kind.get(key) != "user":
            raise SchedulingError("Only bookings made through requests can be cancelled.")
        del self.occupied[key], self.booking_kind[key]

    def schedule_request(self, user_id, resource_type, group_size, preferred_slot=None,
                         sessions=1, priority_label=None, commit=True):
        """
        Function: schedule_request
        Purpose : Build and solve an AIMA CSP for one booking request.
                  Variables  : Session_1 .. Session_n
                  Domain     : (slot, room) of the right type, enough
                               capacity, still free, user not busy
                  Constraints: sessions in increasing (different) slots
                  Preference : preferred slot first; Urgent/High priority
                               (from the ANN) prefers the earliest slot;
                               smallest room that fits keeps big rooms free
        Returns : dict with success flag, assignments, statistics, reasons
        """
        if resource_type not in config.RESOURCE_TYPES:
            raise SchedulingError(f"Unknown resource type '{resource_type}'.")
        if group_size <= 0:
            raise SchedulingError("Group size must be a positive number.")
        if not 1 <= sessions <= len(config.TIME_SLOTS):
            raise SchedulingError(f"Sessions must be between 1 and {len(config.TIME_SLOTS)}.")
        if preferred_slot is not None and preferred_slot not in config.TIME_SLOTS:
            raise SchedulingError(f"Preferred slot must be one of {config.TIME_SLOTS}.")

        busy_slots = set(config.USER_BUSY_SLOTS.get(user_id, []))
        candidate_values = [
            (slot, room) for slot in config.TIME_SLOTS for room, info in config.ROOMS.items()
            if info["type"] == resource_type and info["capacity"] >= group_size
            and (slot, room) not in self.occupied and slot not in busy_slots]
        session_names = [f"Session_{number}" for number in range(1, sessions + 1)]
        csp = CampusCSP(session_names, {name: candidate_values for name in session_names})
        for index in range(len(session_names) - 1):
            csp.add_constraint(session_names[index], session_names[index + 1],
                               comes_before, "sessions in increasing slots")
        urgent = priority_label in ("Urgent", "High")

        def value_preference(_, value):
            """
            Function: value_preference
            Purpose : Tie-break key after LCV - see schedule_request.
            """
            preferred_rank = 0 if preferred_slot and value[0] == preferred_slot else 1
            capacity = config.ROOMS[value[1]]["capacity"]
            if urgent:
                return (slot_index(value), preferred_rank, capacity)
            return (preferred_rank, capacity, slot_index(value))

        solution, statistics = (solve_csp(csp, value_preference=value_preference)
                                if candidate_values else (None, {"assignments": 0, "backtracks": 0,
                                                                 "ac3_pruned": 0, "milliseconds": 0}))
        reasons = []
        if solution is None:
            if not any(info["type"] == resource_type and info["capacity"] >= group_size
                       for info in config.ROOMS.values()):
                reasons.append(f"No {resource_type} has capacity for {group_size} people")
            elif not candidate_values:
                reasons.append(f"Every suitable {resource_type} is already booked in your free slots")
            else:
                reasons.append(f"Not enough free slots for {sessions} separate sessions")
            return {"success": False, "assignments": [], "statistics": statistics,
                    "reasons": reasons, "domain_size": len(candidate_values)}

        assignments = []
        for name in session_names:
            slot, room = solution[name]
            if commit:
                self.occupied[(slot, room)] = f"{user_id} ({resource_type})"
                self.booking_kind[(slot, room)] = "user"
            assignments.append({"session": name, "slot": slot, "room": room,
                                "building": config.ROOMS[room]["building"],
                                "capacity": config.ROOMS[room]["capacity"]})
        if preferred_slot and assignments[0]["slot"] != preferred_slot:
            reasons.append(f"Preferred slot {preferred_slot} was not available")
        if urgent:
            reasons.append(f"{priority_label} priority: earliest free slot preferred")
        return {"success": True, "assignments": assignments, "statistics": statistics,
                "reasons": reasons, "domain_size": len(candidate_values)}
