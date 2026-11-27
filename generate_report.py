"""
generate_report.py
-----------------------------------------------------------------------
Builds the project report as a Microsoft Word file (python-docx):
  * overview, objectives, architecture, request lifecycle
  * modules completed (rubric table) and the AI concepts used (AIMA)
  * the graphical UI (bonus) with its screenshots
  * the sequence to run the program (PyCharm and terminal)
  * console screenshots of every task and all generated charts
  * the complete source code of every Python file

UI screenshots: open the app (python app.py) and click
"Report screenshots" in the sidebar first; the images in
outputs/screenshots/ui_*.png are then included automatically.

Run:  python generate_report.py
-----------------------------------------------------------------------
"""

import contextlib
import glob
import io
import os

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

import aima_bridge
import config
import visualizer
from csp_scheduler import compare_solver_configurations, solve_exam_schedule
from main import DEMO_REQUESTS, process_batch_csv
from response_layer import format_response
from router import PIPELINES, SmartCampusSystem
from search_navigation import ALL_ALGORITHMS, compare_algorithms

REPORT_DOCX_PATH = os.path.join(config.PROJECT_DIRECTORY, "Smart_Campus_AI_Report.docx")
MAX_LINES_PER_SCREENSHOT = 58
UI_SCREENSHOT_CAPTIONS = {
    "desk": "Service Desk - a Full_Service_Request animated through ANN -> Logic -> CSP -> Search.",
    "desk_rejected": "Service Desk - Sara's Eligibility_Check rejected by Logic/KB with the missing premise.",
    "navigation": "Campus Navigator - AIMA search algorithms compared, expanded nodes numbered on the map.",
    "knowledge": "Knowledge Base - FolKB facts and rules, backward-chaining proof tree.",
    "scheduler": "CSP Scheduler - G1-G6 constraint graph, AIMA backtracking statistics and comparison.",
    "ann": "ANN Priority - learning curves, metrics and the live what-if predictor.",
    "history": "History & Batch - every response with status counters and the full final response.",
}


def source_files():
    """
    Function: source_files
    Purpose : Every Python file of the project, entry points first.
    """
    first = ["app.py", "main.py", "aima_bridge.py", "config.py", "preprocessing.py", "router.py",
             "ann_module.py", "knowledge_base.py", "csp_scheduler.py", "search_navigation.py",
             "response_layer.py", "visualizer.py"]
    ui_files = sorted(os.path.relpath(p, config.PROJECT_DIRECTORY)
                      for p in glob.glob(os.path.join(config.PROJECT_DIRECTORY, "qt_ui", "*.py")))
    return first + ui_files + ["generate_report.py"]


def capture_output(function, *arguments, **keyword_arguments):
    """
    Function: capture_output
    Purpose : Run a function while capturing everything it prints.
    Returns : (function_result, captured_text)
    """
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        result = function(*arguments, **keyword_arguments)
    return result, buffer.getvalue()


def text_to_screenshots(console_text, base_name, title):
    """
    Function: text_to_screenshots
    Purpose : Render console text as terminal-style PNGs (split if long).
    """
    lines = console_text.rstrip("\n").splitlines()
    paths = []
    for index in range(0, max(len(lines), 1), MAX_LINES_PER_SCREENSHOT):
        chunk = "\n".join(lines[index:index + MAX_LINES_PER_SCREENSHOT])
        suffix = f"_{index // MAX_LINES_PER_SCREENSHOT + 1}" if len(lines) > MAX_LINES_PER_SCREENSHOT else ""
        paths.append(visualizer.render_console_screenshot(chunk, f"{base_name}{suffix}.png", title))
    return paths


def collect_evidence():
    """
    Function: collect_evidence
    Purpose : Run every task of the project and keep its output as images.
    Returns : (list of report sections, ANN metrics dict)
    """
    config.ensure_directories()
    system = SmartCampusSystem(verbose=False)
    sections = []

    demo_text = ""
    for number, demo in enumerate(DEMO_REQUESTS, start=1):
        demo_text += f">>> Demo {number}: {demo['title']}\n{format_response(system.process_request(demo['request']))}\n\n"
    sections.append({"title": "Request pipelines (one demo per request type)",
                     "description": "Each response shows the router's pipeline, the modules that ran, the "
                                    "priority, permission proof, assignment, route and numbered explanation.",
                     "images": text_to_screenshots(demo_text, "report_demo", "python main.py  ->  2. Run demo requests")})

    _, batch_text = capture_output(process_batch_csv, system)
    sections.append({"title": "Batch processing of data/campus_requests.csv",
                     "description": "Every CSV row goes through the same pipeline; bad rows become INVALID "
                                    "responses instead of crashing the program.",
                     "images": text_to_screenshots(batch_text, "report_batch", "3. Process batch CSV")})

    knowledge_base = system.knowledge_base
    kb_lines = ["RULES"] + [f"  {name}: {rule}   # {text}" for name, rule, text in knowledge_base.rules]
    for query in ("Eligible(Ali, AI)", "Eligible(Sara, AI)", "UsesLab(DrKhan, Lab1)", "Eligible(x, MachineLearning)"):
        result = knowledge_base.ask(query)
        kb_lines += ["", f"ASK {query}  ->  {'ENTAILED' if result['entailed'] else 'NOT ENTAILED'}"]
        kb_lines += [f"   answer: {a}" for a in result["answers"]]
        kb_lines += [f"   proof : {step}" for step in result["proof"]]
        kb_lines += [f"   missing: {reason}" for reason in result["missing"]]
    derived = knowledge_base.forward_chain()
    kb_lines += ["", f"FORWARD CHAINING (fol_fc_ask): {len(derived)} new facts"]
    kb_lines += [f"   {row['fact']:38s} by {row['rule']:4s} from {', '.join(row['premises'])}" for row in derived]
    sections.append({"title": "Logic / Knowledge Base (AIMA FolKB)",
                     "description": "Rules R1-R17, backward-chaining proofs, failure explanations and forward chaining.",
                     "images": text_to_screenshots("\n".join(kb_lines), "report_kb", "5. Knowledge base")})

    route_results = compare_algorithms("Hostel", "Seminar_Room", ALL_ALGORITHMS, system.campus_graph)
    route_lines = [f"Route Hostel -> Seminar_Room   (A* heuristic = {system.campus_graph.heuristic_scale:.3f} x "
                   "straight-line distance, admissible)", "",
                   f"{'Algorithm':14s}{'Cost':>6s}{'Stops':>7s}{'Expanded':>10s}{'Optimal':>9s}  Path"]
    route_lines += [f"{r['algorithm']:14s}{r['cost']!s:>6}{r['hops']:>7}{r['nodes_expanded']:>10}"
                    f"{'yes' if r['optimal'] else 'no':>9}  {' -> '.join(r['path']) or r['note']}" for r in route_results]
    a_star_path = next(r["path"] for r in route_results if r["algorithm"] == "A*")
    sections.append({"title": "Search & Navigation (AIMA search)",
                     "description": "All AIMA algorithms on the same route, the comparison chart and the A* route.",
                     "images": text_to_screenshots("\n".join(route_lines), "report_search", "6. Campus navigation")
                     + [visualizer.plot_algorithm_comparison(route_results, "report_search_comparison.png"),
                        visualizer.plot_campus_graph(system.campus_graph, a_star_path,
                                                     "A* route Hostel -> Seminar_Room", "report_campus_route.png")]})

    exam = solve_exam_schedule()
    csp_text = (exam["schedule"].to_string(index=False) + "\n\n" + str(exam["statistics"])
                + f"\nViolations: {exam['violations'] or 'none'}\n\nSolver comparison:\n"
                + compare_solver_configurations().to_string(index=False))
    sections.append({"title": "CSP Scheduler (AIMA csp)",
                     "description": "G1-G6 exam timetable from the CSP diagram, solver comparison and the room grid "
                                    "after the demo bookings.",
                     "images": text_to_screenshots(csp_text, "report_csp", "7. CSP exam & room schedule")
                     + [visualizer.plot_schedule(system.scheduler.booking_table(), "report_room_schedule.png")]})

    predictor = system.priority_predictor
    metrics = predictor.metrics
    sections.append({"title": "ANN Priority Module (AIMA learning)",
                     "description": f"Perceptron test accuracy {metrics['perceptron_accuracy']:.1%}; MLP test "
                                    f"accuracy {metrics['mlp_accuracy']:.1%} on {metrics['test_size']} held-out samples.",
                     "images": [visualizer.plot_training_history(predictor.perceptron.history,
                                                                 "Perceptron (AIMA) - accuracy per epoch",
                                                                 "report_perceptron.png"),
                                visualizer.plot_training_history(predictor.mlp.history,
                                                                 "MLP 7-4-3-4 (AIMA) - accuracy per epoch",
                                                                 "report_mlp.png"),
                                visualizer.plot_confusion_matrix(metrics["mlp_confusion"], config.PRIORITY_CLASSES,
                                                                 "MLP confusion matrix", "report_mlp_confusion.png"),
                                visualizer.plot_class_distribution(metrics["class_distribution"],
                                                                   "report_class_distribution.png")]})
    return sections, metrics


def add_bullets(document, items):
    """
    Function: add_bullets
    Purpose : Add a bulleted list.
    """
    for item in items:
        document.add_paragraph(item, style="List Bullet")


def add_table(document, header, rows):
    """
    Function: add_table
    Purpose : Add a grid table with a bold header row.
    """
    table = document.add_table(rows=1, cols=len(header))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, text in zip(table.rows[0].cells, header):
        cell.text = text
        cell.paragraphs[0].runs[0].bold = True
    for row in rows:
        for cell, text in zip(table.add_row().cells, row):
            cell.text = str(text)
    document.add_paragraph()


def add_code_block(document, code_text):
    """
    Function: add_code_block
    Purpose : Source code in a small monospace font.
    """
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run(code_text)
    run.font.name = "Consolas"
    run.font.size = Pt(7.5)


def add_picture(document, path, caption=None):
    """
    Function: add_picture
    Purpose : Centered picture with an optional italic caption.
    """
    document.add_picture(path, width=Inches(6.3))
    document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if caption:
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = paragraph.add_run(caption)
        run.italic, run.font.size = True, Pt(9)


def build_document(sections, metrics):
    """
    Function: build_document
    Purpose : Write the full Word report and return its path.
    """
    document = Document()
    document.core_properties.author = "FaziOps"
    document.core_properties.last_modified_by = "FaziOps"
    document.core_properties.title = "Smart Campus AI Decision Support and Automation System"
    document.core_properties.comments = ""
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    for text, size, bold in (("National University of Computing & Emerging Sciences", 14, True),
                             ("AL2002 - Artificial Intelligence Lab (Fall 2026)", 12, False),
                             ("Semester Capstone Project  |  Section 5B  |  Software Engineering", 12, False),
                             ("", 12, False),
                             ("Smart Campus AI Decision Support and Automation System", 22, True),
                             ("Built on the AIMA library (aima-python) with a graphical user interface", 12, False),
                             ("", 12, False), ("Group members:", 12, True),
                             ("__________________  (24F-____)", 12, False), ("__________________  (24F-____)", 12, False),
                             ("__________________  (24F-____)", 12, False)):
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = paragraph.add_run(text)
        run.font.size, run.bold = Pt(size), bold
        if size == 22:
            run.font.color.rgb = RGBColor(0x31, 0x2E, 0x81)
    document.add_page_break()

    document.add_heading("1. Project Overview", level=1)
    document.add_paragraph(
        "The Smart Campus AI Decision Support and Automation System is one connected service desk for a "
        "university campus. A Student, Instructor or Staff member submits a structured request. Input & "
        "Preprocessing validates it, the Request Router chooses the pipeline for its request type, the selected AI "
        "modules (ANN, Logic / Knowledge Base, CSP, Search) run in order, and the Final Response Layer combines "
        "their outputs into one explained answer. Every AI algorithm comes from the AIMA library (aima-python, "
        "the code of 'Artificial Intelligence: A Modern Approach'). A PySide6 (Qt) desktop UI shows the whole "
        "pipeline live and gives one interactive page per module.")
    document.add_heading("2. Objectives", level=1)
    add_bullets(document, ["Design a unified AI-based smart campus platform.",
                           "Integrate classical AI (Search, Logic, CSP) with modern AI (ANN).",
                           "Model realistic campus decision-support scenarios.",
                           "Route structured requests through pipelines instead of isolated algorithm demos.",
                           "Produce explainable and modular AI behaviour."])

    document.add_heading("3. Architecture and Request Lifecycle", level=1)
    add_bullets(document, ["1. User submits a structured request (UI form, CLI form, demo or CSV row).",
                           "2. Input & Preprocessing validates and standardizes it and prepares the ANN features.",
                           "3. Request Router selects the pipeline from request_type.",
                           "4. The relevant AI modules execute; Logic / KB can stop the pipeline (gatekeeper).",
                           "5. The Final Response is shown to the user and logged in outputs/results_log.csv."])
    add_table(document, ["Request type", "Pipeline (in order)"],
              [(name, " -> ".join(modules)) for name, modules in PIPELINES.items()])
    add_table(document, ["Responsibility", "Module", "File", "AIMA used"], [
        ("User intent", "User input / UI", "app.py, qt_ui/, main.py", "-"),
        ("Validation / features", "Input & Preprocessing", "preprocessing.py", "-"),
        ("Control flow", "Request Router", "router.py", "-"),
        ("Priority estimation", "ANN", "ann_module.py", "learning.py"),
        ("Permission & rules", "Logic / KB", "knowledge_base.py", "logic.py"),
        ("Allocation", "CSP", "csp_scheduler.py", "csp.py"),
        ("Navigation", "Search", "search_navigation.py", "search.py"),
        ("Communication", "Final Response", "response_layer.py", "-")])

    document.add_heading("4. Modules Completed", level=1)
    add_table(document, ["Component", "Marks", "Status", "What was implemented"], [
        ("Input & Preprocessing", 10, "Completed", "Required fields per type, alias / case normalisation, range "
                                                    "checks, custom exception, 7-feature ANN vector"),
        ("ANN Priority Prediction", 20, "Completed",
         f"AIMA network + BackPropagationLearner: Perceptron ({metrics['perceptron_accuracy']:.1%}) and "
         f"MLP 7-4-3-4 ({metrics['mlp_accuracy']:.1%}); learning curves, confusion matrices"),
        ("Logic / Knowledge Base", 20, "Completed", "AIMA FolKB, fol_bc_ask, fol_fc_ask; rules R1-R4 from the FOL "
                                                     "diagram + R5-R17; proof trees and failure explanations"),
        ("CSP Scheduler", 15, "Completed", "AIMA CSP, backtracking_search, MRV, LCV, forward checking, MAC, AC3, "
                                            "min_conflicts; G1-G6 exam timetable and room bookings"),
        ("Search Navigation", 15, "Completed", "AIMA GraphProblem: BFS, UCS, A* (admissible heuristic) + demo DFS, "
                                                "DLS, IDS, Greedy, RBFS, Bidirectional"),
        ("Final Response & Integration", 10, "Completed", "Router pipelines, combined explained response, CSV log"),
        ("Documentation & Code Quality", 10, "Completed", "Comment block on every function, clear names, "
                                                           "exception handling, this report"),
        ("Bonus: User Interface", "bonus", "Completed", "PySide6 (Qt) desktop app connected to every module (section 6)")])

    document.add_heading("5. AI Concepts Used", level=1)
    concepts = [
        ("5.1 Input & Preprocessing",
         "Every request needs user_id, role and request_type plus the fields of its type. Text is normalised so "
         "'nav' and 'navigation_only' become Navigation_Only and 'ai lab' becomes AI_Lab. Numbers are range checked "
         "(severity 1-5, group size 1-500). User ids must start with a letter because they become FOL constants. "
         "Errors raise RequestValidationError, so bad data never crashes the system. For ANN requests the feature "
         "vector x1 Role, x2 RequestType, x3 Severity, x4 TimeSensitivity, x5 CrowdLevel, x6 Distance, "
         "x7 Eligibility is built, min-max scaled to [0, 1]."),
        ("5.2 Request Router",
         "A table maps each request type to an ordered module list. The router runs them one by one, times "
         "them, and stops when Logic / KB rejects or CSP finds no assignment. CSP never runs before Logic."),
        ("5.3 ANN Priority Module (aima learning.py)",
         "A synthetic dataset of 1500 requests is generated (urgency = weighted inputs + noise, cut into Urgent, "
         "High, Normal, Low). Examples are wrapped in AIMA DataSet objects with a constant bias input (the 'b' of "
         "the diagrams). The Perceptron is aima network(8, [], 1); the MLP is aima network(8, [4, 3], 4), exactly "
         "the 7-4-3-4 diagram. Both are trained with aima BackPropagationLearner one epoch at a time so a learning "
         "curve can be recorded. The ANN predicts priority only: it never approves or rejects a request."),
        ("5.4 Logic / Knowledge Base (aima logic.py)",
         "The KB is an AIMA FolKB of first-order definite clauses written with expr(), e.g. "
         "(Student(x) & Completed(x, ProgrammingFundamentals)) ==> Eligible(x, AI). R1-R4 are exactly the FOL "
         "diagram (R1 Eligible, R2 Teaches->Instructor, R3 Enrolled->UsesLab, R4 Instructor->UsesLab); R5-R17 add "
         "roles, prerequisites, booking and urgent-service permissions. Queries are answered with fol_bc_ask "
         "(backward chaining); fol_fc_ask (forward chaining) derives every entailed fact. A tracing copy of AIMA's "
         "fol_bc_or / fol_bc_and records which clause proved each goal to show proof trees, and failed queries "
         "list the missing premises, e.g. 'R1 needs Completed(Sara, ProgrammingFundamentals)'."),
        ("5.5 CSP Scheduler (aima csp.py)",
         "Variables take (time slot, room) values; unary constraints remove rooms of the wrong type or capacity. "
         "The CSP diagram's constraints are G1!=G2, G1!=G4, G2!=G4, G3!=G5, G3!=G6, G5!=G6, G1!=G3 (examiner), "
         "G2!=G5 (supervisor), G4 < G3 (precedence), plus no room double-booking. AIMA AC3 prunes domains, then "
         "backtracking_search runs with mrv, lcv and forward_checking (MAC and min_conflicts are available for "
         "comparison). Booking requests are solved as a CSP against current bookings; the ANN priority only "
         "changes value ordering (urgent requests prefer the earliest slot)."),
        ("5.6 Search & Navigation (aima search.py)",
         "The campus map (13 buildings, 19 weighted edges, coordinates) is an AIMA UndirectedGraph and every "
         "query an AIMA GraphProblem. Policy: breadth_first_graph_search for fewest stops, astar_search for "
         "weighted routes with a heuristic, uniform_cost_search as the fallback. AIMA's default straight-line "
         "heuristic overestimates some edges on this map, so h(n) = k x distance with k = min(cost / length) over "
         "all edges keeps A* admissible and optimal. DFS, DLS, IDS, greedy best-first, RBFS and bidirectional "
         "search are run for comparison; InstrumentedProblem counts expanded nodes."),
        ("5.7 Final Response Layer",
         "Combines priority, authorization with proofs, assignment, route and a numbered explanation into one "
         "answer with a status (COMPLETED, APPROVED, DISPATCHED, REJECTED, UNSCHEDULABLE, INVALID or ERROR)."),
    ]
    for heading, body in concepts:
        document.add_heading(heading, level=2)
        document.add_paragraph(body)

    document.add_heading("6. Graphical User Interface (bonus)", level=1)
    document.add_paragraph(
        "app.py opens a PySide6 (Qt) desktop application that is wired to the same SmartCampusSystem object as the "
        "CLI, so everything shown is produced live by the AI modules. Pages share state through a small event "
        "bus: a booking made on the Service Desk appears in the Scheduler grid, and a fact told on the Knowledge "
        "Base page immediately changes the result of a request on the Service Desk.")
    add_table(document, ["Page", "What it does"], [
        ("Service Desk", "Request form whose fields change with the request type; animated pipeline "
                         "(Input -> Router -> ANN -> Logic -> CSP -> Search -> Response); status banner; tabs "
                         "for summary, route map, ANN priority chart, logic proof tree and CSP assignment."),
        ("Campus Navigator", "Click buildings to choose a route; compare 9 AIMA algorithms; numbered expansion "
                             "order on the map; animated search; h(n) overlay."),
        ("Knowledge Base", "Tell / retract facts, ask queries with fol_bc_ask (proof tree), run fol_fc_ask."),
        ("CSP Scheduler", "G1-G6 constraint graph coloured by slot; switch MRV / LCV / AC-3 / FC / MAC / "
                          "min-conflicts; compare configurations; live room booking grid with cancel."),
        ("ANN Priority", "Accuracy tiles, learning curves, confusion matrices, retraining in the background, "
                         "what-if sliders for x1..x7 with instant predictions."),
        ("History & Batch", "Demo scenarios, batch CSV, status counters, full final response, CSV export.")])
    ui_shots = sorted(glob.glob(os.path.join(config.SCREENSHOT_DIRECTORY, "ui_*.png")))
    if ui_shots:
        for path in ui_shots:
            key = os.path.basename(path)[6:-4]
            add_picture(document, path, UI_SCREENSHOT_CAPTIONS.get(key, key))
    else:
        document.add_paragraph("[UI screenshots: run python app.py, click 'Report screenshots' in the "
                               "sidebar, then run generate_report.py again.]")

    document.add_heading("7. How to Run (Sequence)", level=1)
    add_bullets(document, [
        "1. Install Python 3.9+ and clone aima-python (git clone https://github.com/aimacode/aima-python.git), "
        "then pip install -r requirements.txt inside it (and git submodule init / update for aima-data).",
        "2. Put the SmartCampusAI folder inside (or next to) the aima-python folder, or set AIMA_PATH.",
        "3. In PyCharm open the SmartCampusAI folder, select the interpreter that has aima's requirements, and run "
        "pip install -r requirements.txt for this project.",
        "4. Graphical UI: right-click app.py > Run 'app'.  Command line: right-click main.py > Run 'main'.",
        "5. Service Desk: choose 'Load an example' or fill the form and press Submit request.",
        "6. Other pages: Navigator, Knowledge Base, CSP Scheduler, ANN Priority, History & Batch.",
        "7. Optional: python generate_report.py rebuilds this report."])
    add_table(document, ["Sample user", "Role in KB", "Useful for"], [
        ("Ali", "Student, completed ProgrammingFundamentals, enrolled in AI", "Eligible for AI, can book ComputerLab"),
        ("Sara", "Student, no completed courses", "Rejections (tell Completed(Sara, ...) to fix)"),
        ("Ahmed / Fatima", "Students with completed courses", "Eligibility for other courses"),
        ("DrKhan / DrAyesha", "Instructors (AI / DataStructures)", "Seminar room and exam hall bookings"),
        ("Bilal", "Staff", "Meeting room bookings"),
        ("Any other name", "Not registered", "Role check fails")])

    document.add_heading("8. Results and Screenshots", level=1)
    for section in sections:
        document.add_heading(section["title"], level=2)
        document.add_paragraph(section["description"])
        for image_path in section["images"]:
            add_picture(document, image_path)

    document.add_heading("9. Assumptions and Design Constraints", level=1)
    add_bullets(document, ["Users provide structured input (form fields or CSV columns).",
                           "The campus map is predefined (taken from the project diagrams).",
                           "Knowledge base rules are consistent definite clauses (no negation).",
                           "The ANN only predicts priority; it never approves or rejects requests.",
                           "The ANN dataset is synthetic because no real campus data was provided.",
                           "Bookings are kept in memory for the session; responses are logged to CSV."])

    document.add_heading("10. Source Code", level=1)
    for file_name in source_files():
        document.add_heading(file_name, level=2)
        with open(os.path.join(config.PROJECT_DIRECTORY, file_name), encoding="utf-8") as source_file:
            add_code_block(document, source_file.read())
    document.save(REPORT_DOCX_PATH)
    return REPORT_DOCX_PATH


if __name__ == "__main__":
    os.chdir(config.PROJECT_DIRECTORY)
    print(f"Using {aima_bridge.describe()}")
    print("Running every task and collecting screenshots and charts...")
    report_sections, ann_metrics = collect_evidence()
    print(f"Word report written: {build_document(report_sections, ann_metrics)}")
    print("Open it in Word and use File > Save As > PDF for the PDF version.")
