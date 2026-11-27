"""
search_navigation.py
-----------------------------------------------------------------------
Module 3.6 - Search & Navigation (built on AIMA search.py)

The campus map from the project diagrams is stored as an AIMA
UndirectedGraph and every route query is an AIMA GraphProblem.

Project policy (operational algorithms):
  * BFS -> unweighted route problems (fewest stops)
           aima: breadth_first_graph_search
  * A*  -> weighted route problems when a heuristic is available
           aima: astar_search
  * UCS -> weighted route problems without a suitable heuristic
           aima: uniform_cost_search

Demo / comparison algorithms (from the master diagram):
  DFS, DLS, IDS, Greedy best-first, RBFS, Bidirectional (MM)
-----------------------------------------------------------------------
"""

import math

import config
from aima_bridge import aima_search


class NavigationError(Exception):
    """Raised when a route cannot be computed (unknown node, no path...)."""


# Building coordinates taken from the "Campus weighted Graph" diagram.
CAMPUS_COORDINATES = {
    "Main_Gate": (0, 4),
    "Parking": (2, 4),
    "Admin_Block": (3, 5),
    "Student_Services": (6, 5),
    "Exam_Hall": (8, 5),
    "Seminar_Room": (10, 4),
    "Library": (6, 2),
    "AI_Lab": (9, 2),
    "Bus_Stop": (0, 1),
    "Medical_Center": (1, 1),
    "Cafeteria": (4, 1),
    "Science_Block": (7, 1),
    "Hostel": (2, 0),
}

# Undirected edges with walking cost, taken from the same diagram.
CAMPUS_EDGES = [
    ("Admin_Block", "Student_Services", 1),
    ("Main_Gate", "Admin_Block", 4),
    ("Admin_Block", "Exam_Hall", 2),
    ("Main_Gate", "Parking", 2),
    ("Exam_Hall", "Seminar_Room", 1),
    ("Student_Services", "Library", 2),
    ("Main_Gate", "Bus_Stop", 1),
    ("Parking", "Bus_Stop", 2),
    ("Main_Gate", "Hostel", 5),
    ("Parking", "Science_Block", 3),
    ("Exam_Hall", "Science_Block", 3),
    ("Seminar_Room", "Science_Block", 2),
    ("Library", "AI_Lab", 3),
    ("AI_Lab", "Science_Block", 1),
    ("Bus_Stop", "Medical_Center", 2),
    ("Medical_Center", "Hostel", 3),
    ("Cafeteria", "Library", 2),
    ("Cafeteria", "Science_Block", 3),
    ("Hostel", "Cafeteria", 2),
]

OPERATIONAL_ALGORITHMS = ["BFS", "UCS", "A*"]
DEMO_ALGORITHMS = ["DFS", "DLS", "IDS", "Greedy", "RBFS", "Bidirectional"]
ALL_ALGORITHMS = OPERATIONAL_ALGORITHMS + DEMO_ALGORITHMS
ALGORITHM_DESCRIPTIONS = {
    "BFS": "Breadth-first graph search (fewest stops)",
    "UCS": "Uniform-cost search (cheapest, no heuristic)",
    "A*": "A* search, f = g + h (cheapest, uses heuristic)",
    "DFS": "Depth-first graph search (demo)",
    "DLS": "Depth-limited search, limit 4 (demo)",
    "IDS": "Iterative deepening search (demo)",
    "Greedy": "Greedy best-first, f = h (demo)",
    "RBFS": "Recursive best-first search (demo)",
    "Bidirectional": "Bidirectional MM search - returns optimal cost only (demo)",
}
DEPTH_LIMIT = 4


class CampusRouteProblem(aima_search.GraphProblem):
    """
    Class: CampusRouteProblem
    Purpose: AIMA GraphProblem for one campus route with an ADMISSIBLE
             heuristic. AIMA's default h() is the plain straight-line
             distance, which OVERESTIMATES some edges on this map (for
             example Admin_Block-Student_Services costs 1 but is 3 units
             apart), so it is scaled by k = min(edge_cost / edge_length).
    """

    def __init__(self, initial, goal, graph, heuristic_scale):
        """
        Function: __init__
        Purpose : Store the AIMA graph and the heuristic scaling factor.
        """
        super().__init__(initial, goal, graph)
        self.heuristic_scale = heuristic_scale

    def h(self, node):
        """
        Function: h
        Purpose : Scaled Euclidean distance from a node (or state) to the goal.
        """
        state = getattr(node, "state", node)
        (x1, y1), (x2, y2) = self.graph.locations[state], self.graph.locations[self.goal]
        return self.heuristic_scale * math.hypot(x1 - x2, y1 - y2)


class TracingProblem(aima_search.InstrumentedProblem):
    """
    Class: TracingProblem
    Purpose: AIMA InstrumentedProblem that additionally remembers the ORDER
             in which states were expanded (used to animate the search).
    """

    def __init__(self, problem):
        """
        Function: __init__
        Purpose : Wrap the problem and start an empty expansion list.
        """
        super().__init__(problem)
        self.expanded_order = []

    def actions(self, state):
        """
        Function: actions
        Purpose : Record the expanded state, then delegate to AIMA.
        """
        self.expanded_order.append(state)
        return super().actions(state)


class CampusMap:
    """
    Class: CampusMap
    Purpose: Holds the AIMA UndirectedGraph of the campus and runs every
             search algorithm on it.
    """

    def __init__(self, edges=None, coordinates=None):
        """
        Function: __init__
        Purpose : Validate the edge list and build the AIMA graph.
        """
        self.edges = list(edges if edges is not None else CAMPUS_EDGES)
        self.coordinates = dict(coordinates if coordinates is not None else CAMPUS_COORDINATES)
        graph_dict = {}
        for node_a, node_b, cost in self.edges:
            if cost <= 0:
                raise NavigationError(f"Edge {node_a}-{node_b} must have a positive cost.")
            graph_dict.setdefault(node_a, {})[node_b] = cost
        self.graph = aima_search.UndirectedGraph(graph_dict)
        self.graph.locations = dict(self.coordinates)
        self.heuristic_scale = self._compute_heuristic_scale()

    # ---------------------------------------------------------------
    # Helpers
    # ---------------------------------------------------------------
    @property
    def nodes(self):
        """
        Function: nodes
        Purpose : Sorted list of every building name on the map.
        """
        return sorted(self.graph.nodes())

    def has_node(self, node_name):
        """
        Function: has_node
        Purpose : True if the building exists on the campus map.
        """
        return node_name in self.graph.graph_dict

    def neighbours(self, node_name):
        """
        Function: neighbours
        Purpose : Dict neighbour -> edge cost for one building.
        """
        return dict(self.graph.get(node_name))

    def heuristic_available(self):
        """
        Function: heuristic_available
        Purpose : A heuristic exists only if every node has coordinates.
        """
        return all(node in self.coordinates for node in self.graph.nodes())

    def _compute_heuristic_scale(self):
        """
        Function: _compute_heuristic_scale
        Purpose : k = min(edge cost / straight-line length) over all edges,
                  so that k * distance never overestimates (admissible and
                  consistent heuristic).
        """
        if not self.heuristic_available():
            return 0.0
        ratios = []
        for node_a, node_b, cost in self.edges:
            (x1, y1), (x2, y2) = self.coordinates[node_a], self.coordinates[node_b]
            length = math.hypot(x1 - x2, y1 - y2)
            if length > 0:
                ratios.append(cost / length)
        return min(ratios) if ratios else 0.0

    def path_cost(self, path):
        """
        Function: path_cost
        Purpose : Sum of the edge costs along a path.
        """
        return sum(self.graph.get(path[i], path[i + 1]) for i in range(len(path) - 1))

    def make_problem(self, source, destination):
        """
        Function: make_problem
        Purpose : Validate the endpoints and build the AIMA GraphProblem.
        """
        for node_name in (source, destination):
            if not self.has_node(node_name):
                raise NavigationError(f"Unknown campus location '{node_name}'. "
                                      f"Valid locations: {', '.join(self.nodes)}")
        return CampusRouteProblem(source, destination, self.graph, self.heuristic_scale)

    # ---------------------------------------------------------------
    # Running the AIMA algorithms
    # ---------------------------------------------------------------
    def run_algorithm(self, algorithm_name, source, destination):
        """
        Function: run_algorithm
        Purpose : Run one AIMA search algorithm on a route query.
        Returns : dict with algorithm, path, hops, cost, nodes_expanded,
                  expanded_order and found flag
        """
        if algorithm_name not in ALL_ALGORITHMS:
            raise NavigationError(f"Unknown algorithm '{algorithm_name}'. Use one of {ALL_ALGORITHMS}.")
        problem = TracingProblem(self.make_problem(source, destination))
        heuristic = problem.problem.h
        runners = {
            "BFS": lambda: aima_search.breadth_first_graph_search(problem),
            "UCS": lambda: aima_search.uniform_cost_search(problem),
            "A*": lambda: aima_search.astar_search(problem, heuristic),
            "DFS": lambda: aima_search.depth_first_graph_search(problem),
            "DLS": lambda: aima_search.depth_limited_search(problem, DEPTH_LIMIT),
            "IDS": lambda: aima_search.iterative_deepening_search(problem),
            "Greedy": lambda: aima_search.best_first_graph_search(problem, heuristic),
            "RBFS": lambda: aima_search.recursive_best_first_search(problem, heuristic),
            "Bidirectional": lambda: aima_search.bidirectional_search(problem),
        }
        try:
            outcome = runners[algorithm_name]()
        except RecursionError:
            raise NavigationError(f"{algorithm_name} exceeded Python's recursion limit.") from None

        result = {"algorithm": algorithm_name, "path": [], "hops": 0, "cost": None,
                  "nodes_expanded": len(problem.expanded_order),
                  "expanded_order": list(problem.expanded_order), "found": False, "note": ""}
        if algorithm_name == "Bidirectional":
            if outcome is not None and outcome != math.inf:
                result.update(found=True, cost=outcome, note="AIMA's MM search returns the optimal cost only")
            return result
        if outcome is None or outcome == "cutoff":
            result["note"] = "cut off by the depth limit" if outcome == "cutoff" else "no route found"
            return result
        path = [node.state for node in outcome.path()]
        result.update(found=True, path=path, hops=len(path) - 1, cost=self.path_cost(path))
        return result


# -------------------------------------------------------------------
# Module-level helpers used by the router and the UI
# -------------------------------------------------------------------
_DEFAULT_MAP = None


def get_campus_graph():
    """
    Function: get_campus_graph
    Purpose : Return one shared CampusMap instance (built lazily).
    """
    global _DEFAULT_MAP
    if _DEFAULT_MAP is None:
        _DEFAULT_MAP = CampusMap()
    return _DEFAULT_MAP


def find_route(source, destination, route_preference=config.DEFAULT_ROUTE_PREFERENCE, campus_map=None):
    """
    Function: find_route
    Purpose : Apply the project search policy and return the route.
                'stops'                 -> unweighted problem   -> BFS
                'distance'              -> weighted + heuristic -> A*
                'distance_no_heuristic' -> weighted, no heuristic -> UCS
    Returns : result dict of the chosen algorithm plus 'policy' text
    """
    campus_map = campus_map or get_campus_graph()
    if route_preference == "stops":
        algorithm, policy = "BFS", "Unweighted problem (fewest stops) -> BFS"
    elif route_preference == "distance_no_heuristic" or not campus_map.heuristic_available():
        algorithm, policy = "UCS", "Weighted problem without heuristic -> UCS (fallback)"
    elif route_preference == "distance":
        algorithm, policy = "A*", "Weighted problem with admissible heuristic -> A*"
    else:
        raise NavigationError(f"Unknown route preference '{route_preference}'. "
                              f"Use one of {config.ROUTE_PREFERENCES}.")
    result = campus_map.run_algorithm(algorithm, source, destination)
    if not result["found"]:
        raise NavigationError(f"No route exists from {source} to {destination}.")
    result["policy"] = policy
    return result


def compare_algorithms(source, destination, algorithms=None, campus_map=None):
    """
    Function: compare_algorithms
    Purpose : Run several AIMA algorithms on the same query so they can be
              compared side by side (path, stops, cost, nodes expanded).
    Returns : list of result dicts, each with an 'optimal' flag
    """
    campus_map = campus_map or get_campus_graph()
    algorithms = algorithms or OPERATIONAL_ALGORITHMS
    results = [campus_map.run_algorithm(name, source, destination) for name in algorithms]
    optimal_cost = campus_map.run_algorithm("UCS", source, destination)["cost"]
    for result in results:
        result["optimal"] = result["found"] and result["cost"] == optimal_cost
    return results
