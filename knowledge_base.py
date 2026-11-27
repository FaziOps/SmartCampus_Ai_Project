"""
knowledge_base.py
-----------------------------------------------------------------------
Module 3.4 - Logic / Knowledge Base (built on AIMA logic.py)

The campus knowledge base is an AIMA FolKB of first-order DEFINITE
clauses written with AIMA's expr() syntax:

    Student(Ali)                                            (fact)
    (Student(x) & Completed(x, ProgrammingFundamentals))
                     ==> Eligible(x, AI)                    (rule R1)

AIMA convention: lower-case symbols (x, c, r) are VARIABLES and
Capitalised symbols (Ali, AI, Lab1) are CONSTANTS.

Reasoning used:
  * Backward chaining  - aima fol_bc_ask   (answers queries)
  * Forward chaining   - aima fol_fc_ask   (derives every entailed fact)
  * Proof explanation  - a tracing copy of AIMA's fol_bc_or / fol_bc_and
                         that also records WHICH clause proved each goal
                         (uses AIMA unify / subst / standardize_variables)

It is the gatekeeper of the platform: if the request is not entailed,
the pipeline stops and the rejection is explained.
-----------------------------------------------------------------------
"""

import config
from aima_bridge import aima_logic

expr = aima_logic.expr
_unify = getattr(aima_logic, "unify_mm", aima_logic.unify)


class KnowledgeBaseError(Exception):
    """Raised for malformed facts, rules or queries."""


# -------------------------------------------------------------------
# Facts and rules of the campus (R1-R4 exactly as in the FOL diagram)
# -------------------------------------------------------------------
DIAGRAM_FACTS = [
    "Teaches(DrKhan, AI)",
    "Enrolled(Ali, AI)",
    "Student(Sara)",
    "Student(Ali)",
    "Completed(Ali, ProgrammingFundamentals)",
]
CAMPUS_FACTS = [
    "Student(Ahmed)", "Student(Fatima)",
    "Completed(Fatima, ProgrammingFundamentals)",
    "Completed(Ahmed, ProgrammingFundamentals)", "Completed(Ahmed, DataStructures)",
    "Completed(Ahmed, AI)",
    "Enrolled(Fatima, DataStructures)",
    "Teaches(DrAyesha, DataStructures)",
    "Staff(Bilal)",
    "Course(ProgrammingFundamentals)", "Course(AI)", "Course(DataStructures)",
    "Course(MachineLearning)", "Course(Databases)",
    "Prerequisite(AI, ProgrammingFundamentals)",
    "Prerequisite(DataStructures, ProgrammingFundamentals)",
    "Prerequisite(MachineLearning, AI)",
    "Prerequisite(Databases, DataStructures)",
]
CAMPUS_RULES = [
    ("R1", "(Student(x) & Completed(x, ProgrammingFundamentals)) ==> Eligible(x, AI)",
     "A student who completed Programming Fundamentals is eligible for AI"),
    ("R2", "Teaches(x, AI) ==> Instructor(x, AI)", "Whoever teaches AI is an AI instructor"),
    ("R3", "Enrolled(x, AI) ==> UsesLab(x, Lab1)", "Students enrolled in AI may use Lab1"),
    ("R4", "Instructor(x, AI) ==> UsesLab(x, Lab1)", "The AI instructor may use Lab1"),
    ("R5", "Teaches(x, c) ==> Instructor(x, c)", "Whoever teaches a course is its instructor"),
    ("R6", "(Student(x) & Prerequisite(c, p) & Completed(x, p)) ==> Eligible(x, c)",
     "A student is eligible for a course after completing its prerequisite"),
    ("R7", "Student(x) ==> HasRole(x, Student)", "Student role"),
    ("R8", "Instructor(x, c) ==> HasRole(x, Instructor)", "Instructor role"),
    ("R9", "Staff(x) ==> HasRole(x, Staff)", "Staff role"),
    ("R10", "HasRole(x, Student) ==> CanBook(x, StudyRoom)", "Students can book study rooms"),
    ("R11", "HasRole(x, Instructor) ==> CanBook(x, StudyRoom)", "Instructors can book study rooms"),
    ("R12", "HasRole(x, Instructor) ==> CanBook(x, SeminarRoom)", "Instructors can book seminar rooms"),
    ("R13", "HasRole(x, Instructor) ==> CanBook(x, ExamHall)", "Instructors can book exam halls"),
    ("R14", "UsesLab(x, Lab1) ==> CanBook(x, ComputerLab)", "Anyone allowed in Lab1 can book a computer lab"),
    ("R15", "HasRole(x, Staff) ==> CanBook(x, MeetingRoom)", "Staff can book meeting rooms"),
    ("R16", "HasRole(x, Instructor) ==> CanBook(x, MeetingRoom)", "Instructors can book meeting rooms"),
    ("R17", "HasRole(x, r) ==> CanRequest(x, UrgentService)",
     "Every registered campus member can request urgent services"),
]


# -------------------------------------------------------------------
# Expression helpers
# -------------------------------------------------------------------
def parse_sentence(text):
    """
    Function: parse_sentence
    Purpose : Convert text to an AIMA Expr, turning syntax errors into a
              KnowledgeBaseError with a readable message.
    """
    if not isinstance(text, str) or not text.strip():
        raise KnowledgeBaseError("Please type a sentence such as Eligible(Ali, AI).")
    try:
        return expr(text.strip())
    except Exception as error:               # AIMA raises SyntaxError / ValueError / TypeError
        raise KnowledgeBaseError(f"Could not parse '{text}': {error}") from None


def is_atomic(sentence):
    """
    Function: is_atomic
    Purpose : True for an atomic sentence Predicate(arg1, ...) whose
              arguments are plain symbols.
    """
    return (isinstance(sentence, aima_logic.Expr) and sentence.op[:1].isupper()
            and sentence.op.isidentifier() and len(sentence.args) > 0
            and all(isinstance(arg, aima_logic.Expr) and not arg.args for arg in sentence.args))


def parse_atom(text):
    """
    Function: parse_atom
    Purpose : Parse and validate an atomic sentence (query or fact).
    """
    sentence = parse_sentence(text)
    if not is_atomic(sentence):
        raise KnowledgeBaseError(f"'{text}' must look like Predicate(Arg1, Arg2) "
                                 "with a Capitalised predicate name.")
    return sentence


def sentence_variables(sentence):
    """
    Function: sentence_variables
    Purpose : Variables of a sentence in order of appearance (AIMA style:
              lower-case symbols).
    """
    found = []
    for arg in getattr(sentence, "args", ()):
        if aima_logic.is_variable(arg) and arg not in found:
            found.append(arg)
        elif getattr(arg, "args", None):
            found += [v for v in sentence_variables(arg) if v not in found]
    return found


def resolve(theta, sentence):
    """
    Function: resolve
    Purpose : Apply a substitution repeatedly so chains such as
              x -> v_3 -> Ali are fully resolved (AIMA's subst does one step).
    """
    for _ in range(20):
        next_sentence = aima_logic.subst(theta, sentence)
        if next_sentence == sentence:
            return sentence
        sentence = next_sentence
    return sentence


class CampusKnowledgeBase:
    """
    Class: CampusKnowledgeBase
    Purpose: Wraps an AIMA FolKB, remembers a name for every clause (fact
             or R1..R17) and answers queries with proofs and explanations.
    """

    MAX_PROOF_DEPTH = 12

    def __init__(self):
        """
        Function: __init__
        Purpose : Create an empty AIMA FolKB plus name/description tables.
        """
        self.kb = aima_logic.FolKB()
        self.clause_names = {}               # Expr -> "fact" / "R1" ...
        self.rule_descriptions = {}          # "R1" -> text
        self.rule_texts = {}                 # "R1" -> Expr

    # ---------------------------------------------------------------
    # TELL / RETRACT
    # ---------------------------------------------------------------
    def tell_fact(self, fact):
        """
        Function: tell_fact
        Purpose : Add a ground atomic fact (no variables) using FolKB.tell.
        Returns : the fact as an Expr
        """
        sentence = parse_atom(fact) if isinstance(fact, str) else fact
        if not is_atomic(sentence):
            raise KnowledgeBaseError(f"{sentence} is not an atomic fact.")
        if sentence_variables(sentence):
            raise KnowledgeBaseError(f"Fact {sentence} must not contain variables "
                                     "(lower-case words are variables; capitalise names).")
        if sentence in self.clause_names:
            raise KnowledgeBaseError(f"{sentence} is already in the knowledge base.")
        self.kb.tell(sentence)
        self.clause_names[sentence] = "fact"
        return sentence

    def tell_rule(self, rule_name, rule_text, description=""):
        """
        Function: tell_rule
        Purpose : Add a definite-clause rule  premises ==> conclusion.
        """
        sentence = parse_sentence(rule_text)
        if not aima_logic.is_definite_clause(sentence) or sentence.op != "==>":
            raise KnowledgeBaseError(f"Rule {rule_name} must be a definite clause 'A & B ==> C'.")
        self.kb.tell(sentence)
        self.clause_names[sentence] = rule_name
        self.rule_descriptions[rule_name] = description
        self.rule_texts[rule_name] = sentence
        return sentence

    def retract_fact(self, fact):
        """
        Function: retract_fact
        Purpose : Remove a fact using FolKB.retract.
        """
        sentence = parse_atom(fact) if isinstance(fact, str) else fact
        if self.clause_names.get(sentence) != "fact":
            raise KnowledgeBaseError(f"{sentence} is not a stored fact.")
        self.kb.retract(sentence)
        del self.clause_names[sentence]
        return sentence

    @property
    def facts(self):
        """
        Function: facts
        Purpose : All stored facts as Expr objects (sorted by text).
        """
        return sorted((c for c, name in self.clause_names.items() if name == "fact"), key=str)

    @property
    def rules(self):
        """
        Function: rules
        Purpose : List of (name, Expr, description) for every rule.
        """
        return [(name, self.rule_texts[name], self.rule_descriptions[name]) for name in self.rule_texts]

    def constants_of(self, predicate):
        """
        Function: constants_of
        Purpose : First arguments of all facts with a given predicate
                  (e.g. every Course(...) name).
        """
        return sorted(str(f.args[0]) for f in self.facts if f.op == predicate)

    # ---------------------------------------------------------------
    # ASK (backward chaining)
    # ---------------------------------------------------------------
    def ask(self, query):
        """
        Function: ask
        Purpose : Answer a query with AIMA fol_bc_ask and build a proof tree.
        Inputs  : query - text such as 'Eligible(Ali, AI)' or an Expr
        Returns : dict with
                    entailed - True/False
                    query    - query text
                    answers  - list of {variable: value} (for open queries)
                    proof    - flat list of readable proof steps
                    tree     - nested proof tree (for the UI)
                    missing  - reasons the query failed
        """
        query = parse_atom(query) if isinstance(query, str) else query
        query_vars = sentence_variables(query)
        answers, seen = [], set()
        for theta in aima_logic.fol_bc_ask(self.kb, query):
            grounded = resolve(theta, query)
            if grounded in seen:
                continue
            seen.add(grounded)
            answers.append({str(v): str(resolve(theta, v)) for v in query_vars})
            if len(answers) >= 25:
                break
        if not answers:
            return {"entailed": False, "query": str(query), "answers": [], "proof": [], "tree": None,
                    "missing": self.explain_failure(query)}
        first_proof = next(self._prove(query, {}, 0), None)
        tree = self._render_tree(first_proof[1], first_proof[0]) if first_proof else None
        return {"entailed": True, "query": str(query), "answers": answers if query_vars else [],
                "proof": self._flatten_tree(tree) if tree else [], "tree": tree, "missing": []}

    # Tracing versions of AIMA's fol_bc_or / fol_bc_and (Figure 9.6)
    def _prove(self, goal, theta, depth):
        """
        Function: _prove
        Purpose : OR-step: try every clause whose conclusion unifies with
                  the goal; yields (theta, proof_node).
        """
        if depth > self.MAX_PROOF_DEPTH:
            return
        for clause in list(self.kb.clauses):
            premises, conclusion = aima_logic.parse_definite_clause(aima_logic.standardize_variables(clause))
            theta1 = _unify(conclusion, goal, theta)
            if theta1 is None:
                continue
            for theta2, children in self._prove_all(premises, theta1, depth + 1):
                yield theta2, {"goal": goal, "by": self.clause_names.get(clause, "?"), "children": children}

    def _prove_all(self, goals, theta, depth):
        """
        Function: _prove_all
        Purpose : AND-step: prove every premise left to right.
        """
        if not goals:
            yield theta, []
            return
        for theta1, first_node in self._prove(aima_logic.subst(theta, goals[0]), theta, depth):
            for theta2, rest_nodes in self._prove_all(goals[1:], theta1, depth):
                yield theta2, [first_node] + rest_nodes

    def _render_tree(self, node, theta):
        """
        Function: _render_tree
        Purpose : Replace variables by their final values in a proof tree.
        """
        return {"goal": str(resolve(theta, node["goal"])), "by": node["by"],
                "children": [self._render_tree(child, theta) for child in node["children"]]}

    def _flatten_tree(self, tree):
        """
        Function: _flatten_tree
        Purpose : Proof tree -> readable steps, premises before conclusions.
        """
        steps = []
        for child in tree["children"]:
            steps += self._flatten_tree(child)
        if tree["by"] == "fact":
            steps.append(f"{tree['goal']} is a known fact")
        else:
            premises = " & ".join(child["goal"] for child in tree["children"])
            steps.append(f"{tree['goal']} by {tree['by']} [{premises}]")
        return steps

    def explain_failure(self, goal):
        """
        Function: explain_failure
        Purpose : For every rule that could conclude the goal, list the
                  premises that cannot be proved - the rejection reason.
        """
        explanations = []
        for name, rule, _ in self.rules:
            premises, conclusion = aima_logic.parse_definite_clause(aima_logic.standardize_variables(rule))
            theta = _unify(conclusion, goal, {})
            if theta is None:
                continue
            missing = []
            for premise in premises:
                grounded = aima_logic.subst(theta, premise)
                proof = next(self._prove(grounded, theta, 1), None)
                if proof is None:
                    missing.append(str(resolve(theta, premise)))
                else:
                    theta = proof[0]
            if missing:
                explanations.append(f"{name} needs {', '.join(missing)}")
        return explanations or [f"No fact or rule can establish {goal}"]

    # ---------------------------------------------------------------
    # Forward chaining
    # ---------------------------------------------------------------
    def forward_chain(self):
        """
        Function: forward_chain
        Purpose : Run AIMA fol_fc_ask on a COPY of the KB until no new fact
                  can be added, then explain each derived fact with the
                  rule that produced it.
        Returns : list of dicts {fact, rule, premises}
        """
        working_kb = aima_logic.FolKB(list(self.kb.clauses))
        for _ in aima_logic.fol_fc_ask(working_kb, expr("NoSuchPredicate(z)")):
            pass                              # consume the generator: it tells new facts
        derived = []
        for fact in working_kb.clauses[len(self.kb.clauses):]:
            proof = self.ask(fact)
            tree = proof["tree"] or {"by": "?", "children": []}
            derived.append({"fact": str(fact), "rule": tree["by"],
                            "premises": [child["goal"] for child in tree["children"]]})
        return sorted(derived, key=lambda row: (row["fact"].split("(")[0], row["fact"]))

    # ---------------------------------------------------------------
    # Gatekeeper checks used by the router
    # ---------------------------------------------------------------
    def is_registered(self, user_id):
        """
        Function: is_registered
        Purpose : True if the KB knows the user under any role.
        """
        return self.ask(expr(f"HasRole({user_id}, r)"))["entailed"]

    def known_roles(self, user_id):
        """
        Function: known_roles
        Purpose : Every role the KB can prove for a user.
        """
        return sorted({answer["r"] for answer in self.ask(expr(f"HasRole({user_id}, r)"))["answers"]})

    def check_role(self, user_id, role):
        """
        Function: check_role
        Purpose : Verify the role claimed in the request (stops a student
                  pretending to be staff).
        """
        result = self.ask(expr(f"HasRole({user_id}, {role})"))
        if not result["entailed"]:
            roles = self.known_roles(user_id)
            result["missing"] = ([f"{user_id} is registered as {', '.join(roles)}, not as {role}"]
                                 if roles else [f"{user_id} is not a registered campus user"])
        return result

    def known_users(self):
        """
        Function: known_users
        Purpose : Dict user -> first provable role (used by UI auto-fill).
        """
        users = {}
        for answer in self.ask(expr("HasRole(u, r)"))["answers"]:
            users.setdefault(answer["u"], answer["r"])
        return dict(sorted(users.items()))


def build_campus_knowledge_base():
    """
    Function: build_campus_knowledge_base
    Purpose : Create the campus KB with the diagram facts, extra campus
              facts and rules R1-R17.
    Returns : CampusKnowledgeBase
    """
    knowledge_base = CampusKnowledgeBase()
    for fact in DIAGRAM_FACTS + CAMPUS_FACTS:
        knowledge_base.tell_fact(fact)
    for rule_name, rule_text, description in CAMPUS_RULES:
        knowledge_base.tell_rule(rule_name, rule_text, description)
    return knowledge_base


def resource_query_for_target(user_id, target):
    """
    Function: resource_query_for_target
    Purpose : Turn an Eligibility_Check target into the matching FOL query.
                course name        -> Eligible(user, course)
                Lab1 / AI_Lab      -> UsesLab(user, Lab1)
                resource type name -> CanBook(user, type)
    """
    if target in ("Lab1", "AI_Lab"):
        return expr(f"UsesLab({user_id}, Lab1)")
    if target in config.RESOURCE_TYPES:
        return expr(f"CanBook({user_id}, {target})")
    return expr(f"Eligible({user_id}, {target})")
