# Smart Campus AI Decision Support and Automation System

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.x-blue.svg)
![UI](https://img.shields.io/badge/UI-PySide6-41cd52.svg)

AL2002 Artificial Intelligence Lab (Fall 2026) semester capstone project by **[FaziOps](https://github.com/FaziOps)**.

A user submits a structured request. **Input & Preprocessing** validates it, the **Request Router** picks
the pipeline, the selected AI modules run, and the **Final Response Layer** combines their outputs into
one explained answer. Every AI algorithm comes from **AIMA**
([aimacode/aima-python](https://github.com/aimacode/aima-python)). A **PySide6 (Qt) desktop UI** (bonus) is
connected to every module.

| Request type           | Pipeline                      |
|------------------------|-------------------------------|
| Navigation_Only        | Search                        |
| Eligibility_Check      | Logic                         |
| Booking_or_Scheduling  | Logic -> CSP                  |
| Urgent_Service_Request | ANN -> Logic -> Search        |
| Full_Service_Request   | ANN -> Logic -> CSP -> Search |

## Setup in PyCharm

1. **aima-python** (skip if you already have it):
   ```
   git clone https://github.com/aimacode/aima-python.git
   cd aima-python
   pip install -r requirements.txt
   git submodule init
   git submodule update
   ```
2. **Clone this repository inside the `aima-python` folder** (or next to it):
   ```
   git clone https://github.com/FaziOps/SmartCampus_Ai_Project.git
   ```
   `aima_bridge.py` finds AIMA automatically. It works with both the new layout (`aima/search.py`) and
   the older flat layout (`search.py`, `logic.py` in the repository root). If AIMA is somewhere else, set
   the environment variable `AIMA_PATH` to the aima-python folder
   (PyCharm: *Run > Edit Configurations > Environment variables*).
3. In PyCharm: **File > Open > SmartCampus_Ai_Project**. Choose the interpreter you used for aima-python
   (*Settings > Project > Python Interpreter*), then in the PyCharm terminal run:
   ```
   pip install -r requirements.txt
   ```
4. Run it:
   - **Graphical UI**: right-click `app.py` and choose **Run 'app'**. The *Smart Campus UI* run
     configuration is also included.
   - **Command line**: right-click `main.py` and choose **Run 'main'**.
   - **Tests**: right-click `tests` and choose **Run 'Python tests in tests'**, or run `python -m unittest`.
   - **Report**: `python generate_report.py` writes `Smart_Campus_AI_Report.docx`.

The trained ANN weights are included (`outputs/models/aima_ann_models.json`). If you delete them, the
first start trains new ones with AIMA in a few seconds.

## The UI

| Page             | What you can do                                                                                     |
|------------------|-----------------------------------------------------------------------------------------------------|
| Service Desk     | Fill a request (fields change per type) or load an example. Watch the pipeline animate. Read the summary, route map, ANN priority chart, logic proof tree and CSP assignment. |
| Campus Navigator | Click two buildings. Compare BFS, UCS, A*, DFS, DLS, IDS, Greedy, RBFS and Bidirectional. See the expansion order and animate a search. |
| Knowledge Base   | Tell or retract facts, ask queries (`fol_bc_ask`) with proof trees, and run forward chaining (`fol_fc_ask`). |
| CSP Scheduler    | See the G1-G6 constraint graph. Switch MRV, LCV, AC-3, FC, MAC or min-conflicts. Compare solvers. Use the live room-booking grid. |
| ANN Priority     | See accuracy, learning curves and confusion matrices. Retrain in the background. Try the what-if sliders for x1..x7. |
| History & Batch  | Run the demo scenarios or a CSV batch, view status counters and full responses, and export them. |

Pages share state through an event bus: a booking made on the Service Desk shows up in the Scheduler,
and a fact you tell the Knowledge Base changes the next request's answer. To try it, tell
`Completed(Sara, ProgrammingFundamentals)`, then run Sara's eligibility check again.

The **Report screenshots** button in the sidebar saves every page to
`outputs/screenshots/ui_*.png`, and `generate_report.py` adds them to the Word report.

## Files

| File                   | Module                                                                   |
|------------------------|--------------------------------------------------------------------------|
| `app.py`               | Graphical UI entry point                                                 |
| `qt_ui/`               | UI pages, widgets, charts, campus map, colours and styles (PySide6)       |
| `main.py`              | Command-line menu entry point                                            |
| `aima_bridge.py`       | Finds and imports aima-python (new or old layout)                         |
| `config.py`            | Roles, request types, rooms, slots, encodings, paths                      |
| `preprocessing.py`     | 3.1 Input & Preprocessing                                                 |
| `router.py`            | 3.2 Request Router                                                        |
| `ann_module.py`        | 3.3 ANN: AIMA `network` + `BackPropagationLearner` (Perceptron, MLP 7-4-3-4) |
| `knowledge_base.py`    | 3.4 Logic/KB: AIMA `FolKB`, `fol_bc_ask`, `fol_fc_ask`, rules R1-R17      |
| `csp_scheduler.py`     | 3.5 CSP: AIMA `CSP`, `backtracking_search`, `mrv`, `lcv`, `forward_checking`, `AC3` |
| `search_navigation.py` | 3.6 Search: AIMA `GraphProblem`, `breadth_first_graph_search`, `astar_search`, `uniform_cost_search` |
| `response_layer.py`    | 3.7 Final Response Layer + CSV log                                        |
| `visualizer.py`        | matplotlib charts for the CLI and the report                              |
| `generate_report.py`   | Builds the Word report                                                    |
| `tests/`               | Unit tests                                                                |

## Sample users in the knowledge base

- **Ali**: Student. Completed ProgrammingFundamentals and enrolled in AI.
- **Sara**: Student with no completed courses. Use her to see rejections.
- **Ahmed**, **Fatima**: Students with completed courses.
- **DrKhan**, **DrAyesha**: Instructors.
- **Bilal**: Staff.

Any other user id is unregistered, so the role check rejects the request.

## Author

**FaziOps** - [github.com/FaziOps](https://github.com/FaziOps)

**Huzaifa-12Imran**  - [github.com/Hzaifa-12Imran](https://github.com/Huzaifa-12Imran)

**ahmad-haseeb129** - [github.com/ahmad-haseeb129](https://github.com/ahmad-haseeb129)

## License

This project is open source under the [MIT License](LICENSE). Copyright (c) 2026 FaziOps.

The AI algorithms come from [aima-python](https://github.com/aimacode/aima-python), which has its own MIT license.
