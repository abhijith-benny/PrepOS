from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any
from uuid import uuid4


JSON_COLUMNS: dict[str, set[str]] = {
    "profiles": {"preferred_days", "preferred_times", "known_languages"},
    "questions": {"options"},
    "events": {"payload"},
    "diagnostic_sessions": {"config", "result", "sections"},
    "cluster_assignments": {"distances"},
    "interview_sessions": {"strengths", "improvements", "current_question"},
    "study_plans": {"config"},
    "generated_questions_pending": {"options"},
    "cards": {"fsrs_state"},
}

BOOL_COLUMNS: dict[str, set[str]] = {
    "attempts": {"correct"},
    "coding_problems": {"added_by_admin"},
    "generated_questions_pending": {"model_check_passed", "reviewed"},
    "reviews": {"correct"},
}

AUTO_ID_TABLES = {
    "users",
    "topics",
    "questions",
    "attempts",
    "events",
    "diagnostic_sessions",
    "cluster_assignments",
    "interview_sessions",
    "interview_turns",
    "study_plans",
    "plan_sessions",
    "coding_problems",
    "coding_assignments",
    "generated_questions_pending",
    "cards",
    "reviews",
}

AUTO_TIMESTAMP_COLUMN: dict[str, str] = {
    "users": "created_at",
    "profiles": "created_at",
    "attempts": "created_at",
    "skill_states": "updated_at",
    "events": "created_at",
    "diagnostic_sessions": "started_at",
    "cluster_assignments": "created_at",
    "interview_sessions": "started_at",
    "interview_turns": "created_at",
    "study_plans": "generated_at",
    "coding_assignments": "assigned_at",
    "generated_questions_pending": "created_at",
    "cards": "created_at",
    "reviews": "reviewed_at",
}

FOREIGN_KEY_MAP: dict[tuple[str, str], tuple[str, str]] = {
    ("questions", "topics"): ("topic_id", "id"),
    ("coding_assignments", "coding_problems"): ("problem_id", "id"),
    ("coding_problems", "topics"): ("topic_id", "id"),
    ("cards", "questions"): ("question_id", "id"),
    ("cards", "topics"): ("topic_id", "id"),
}

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    full_name TEXT,
    target_role TEXT,
    target_date TEXT,
    weekly_hours INTEGER DEFAULT 0,
    preferred_days TEXT,
    preferred_times TEXT,
    department TEXT,
    year_or_semester TEXT,
    known_languages TEXT,
    leetcode_username TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS topics (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    parent_id TEXT REFERENCES topics(id)
);

CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    difficulty INTEGER NOT NULL,
    type TEXT NOT NULL DEFAULT 'mcq',
    body TEXT NOT NULL,
    options TEXT,
    answer TEXT,
    explanation TEXT
);

CREATE TABLE IF NOT EXISTS diagnostic_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    config TEXT NOT NULL DEFAULT '{}',
    result TEXT,
    sections TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    correct INTEGER NOT NULL,
    time_taken_s INTEGER,
    session_id TEXT REFERENCES diagnostic_sessions(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skill_states (
    user_id TEXT NOT NULL,
    topic_id TEXT NOT NULL,
    mastery REAL NOT NULL DEFAULT 0,
    confidence REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, topic_id)
);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    type TEXT NOT NULL,
    payload TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cluster_assignments (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
    cluster_id INTEGER NOT NULL,
    cluster_label TEXT NOT NULL,
    model_version TEXT NOT NULL,
    distances TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    round_type TEXT NOT NULL,
    target_role TEXT NOT NULL DEFAULT 'Software Engineer',
    status TEXT NOT NULL DEFAULT 'in_progress',
    total_questions INTEGER NOT NULL DEFAULT 5,
    current_question_index INTEGER NOT NULL DEFAULT 0,
    overall_score REAL,
    summary_feedback TEXT,
    strengths TEXT NOT NULL DEFAULT '[]',
    improvements TEXT NOT NULL DEFAULT '[]',
    current_question TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS interview_turns (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    turn_number INTEGER NOT NULL,
    topic TEXT,
    question TEXT NOT NULL,
    answer_transcript TEXT,
    audio_url TEXT,
    accuracy_score REAL DEFAULT 0,
    structure_score REAL DEFAULT 0,
    communication_score REAL DEFAULT 0,
    overall_turn_score REAL DEFAULT 0,
    feedback TEXT,
    model_answer TEXT,
    time_taken_s REAL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS study_plans (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    week_start_date TEXT NOT NULL,
    status TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    horizon_weeks INTEGER NOT NULL DEFAULT 1,
    config TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS plan_sessions (
    id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES study_plans(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    day_of_week INTEGER NOT NULL,
    start_time TEXT NOT NULL,
    duration_minutes INTEGER NOT NULL,
    status TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS coding_problems (
    id TEXT PRIMARY KEY,
    leetcode_slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    added_by_admin INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS coding_assignments (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    problem_id TEXT NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    assigned_at TEXT NOT NULL,
    status TEXT NOT NULL,
    verified_at TEXT
);

CREATE TABLE IF NOT EXISTS generated_questions_pending (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    body TEXT NOT NULL,
    options TEXT NOT NULL,
    answer_index INTEGER NOT NULL,
    explanation TEXT NOT NULL,
    model_check_passed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    reviewed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    question_id TEXT NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    origin TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'learning',
    ease REAL NOT NULL DEFAULT 2.5,
    interval_days INTEGER NOT NULL DEFAULT 0,
    repetitions INTEGER NOT NULL DEFAULT 0,
    lapses INTEGER NOT NULL DEFAULT 0,
    due_at TEXT NOT NULL,
    last_review_at TEXT,
    fsrs_state TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, question_id)
);

CREATE INDEX IF NOT EXISTS idx_cards_user_due ON cards(user_id, due_at);

CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY,
    card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    rating INTEGER NOT NULL,
    correct INTEGER NOT NULL,
    time_taken_s INTEGER NOT NULL,
    scheduled_days REAL NOT NULL,
    elapsed_days REAL NOT NULL,
    reviewed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_reviews_user_date ON reviews(user_id, reviewed_at);
"""

SEED_TOPICS: list[tuple[str, str]] = [
    ("Arrays & Strings", "DSA"),
    ("Hashing", "DSA"),
    ("Trees", "DSA"),
    ("Graphs", "DSA"),
    ("Dynamic Programming", "DSA"),
    ("Number System", "aptitude"),
    ("Percentages", "aptitude"),
    ("Profit & Loss", "aptitude"),
    ("Time & Work", "aptitude"),
    ("Averages", "aptitude"),
    ("Operating Systems", "CS core"),
    ("DBMS", "CS core"),
    ("Computer Networks", "CS core"),
    ("OOP", "CS core"),
    ("Compiler Design", "CS core"),
    ("Scalability", "system design"),
    ("API Design", "system design"),
    ("Caching", "system design"),
    ("Messaging", "system design"),
    ("Reliability", "system design"),
    ("Self Introduction", "HR/behavioral"),
    ("Conflict Resolution", "HR/behavioral"),
    ("Leadership", "HR/behavioral"),
    ("Teamwork", "HR/behavioral"),
    ("Career Goals", "HR/behavioral"),
    ("Grammar", "English"),
    ("Vocabulary", "English"),
    ("Reading Comprehension", "English"),
    ("Sentence Correction", "English"),
    ("Usage and Style", "English"),
]

SEED_CODING_PROBLEMS: list[tuple[str, str, str, str]] = [
    ("two-sum", "Two Sum", "Easy", "Arrays & Strings"),
    ("best-time-to-buy-and-sell-stock", "Best Time to Buy and Sell Stock", "Easy", "Arrays & Strings"),
    ("contains-duplicate", "Contains Duplicate", "Easy", "Arrays & Strings"),
    ("product-of-array-except-self", "Product of Array Except Self", "Medium", "Arrays & Strings"),
    ("maximum-subarray", "Maximum Subarray", "Medium", "Arrays & Strings"),
    ("3sum", "3Sum", "Medium", "Arrays & Strings"),
    ("merge-intervals", "Merge Intervals", "Medium", "Arrays & Strings"),
    ("rotate-array", "Rotate Array", "Medium", "Arrays & Strings"),
    ("valid-anagram", "Valid Anagram", "Easy", "Hashing"),
    ("group-anagrams", "Group Anagrams", "Medium", "Hashing"),
    ("two-sum-ii-input-array-is-sorted", "Two Sum II", "Medium", "Hashing"),
    ("longest-consecutive-sequence", "Longest Consecutive Sequence", "Medium", "Hashing"),
    ("top-k-frequent-elements", "Top K Frequent Elements", "Medium", "Hashing"),
    ("design-hashmap", "Design HashMap", "Easy", "Hashing"),
    ("valid-parentheses", "Valid Parentheses", "Easy", "Trees"),
    ("binary-tree-inorder-traversal", "Binary Tree Inorder Traversal", "Easy", "Trees"),
    ("maximum-depth-of-binary-tree", "Maximum Depth of Binary Tree", "Easy", "Trees"),
    ("invert-binary-tree", "Invert Binary Tree", "Easy", "Trees"),
    ("validate-binary-search-tree", "Validate Binary Search Tree", "Medium", "Trees"),
    ("lowest-common-ancestor-of-a-binary-search-tree", "Lowest Common Ancestor of a BST", "Medium", "Trees"),
    ("binary-tree-level-order-traversal", "Binary Tree Level Order Traversal", "Medium", "Trees"),
    ("serialize-and-deserialize-binary-tree", "Serialize and Deserialize Binary Tree", "Hard", "Trees"),
    ("number-of-islands", "Number of Islands", "Medium", "Graphs"),
    ("clone-graph", "Clone Graph", "Medium", "Graphs"),
    ("course-schedule", "Course Schedule", "Medium", "Graphs"),
    ("pacific-atlantic-water-flow", "Pacific Atlantic Water Flow", "Medium", "Graphs"),
    ("rotting-oranges", "Rotting Oranges", "Medium", "Graphs"),
    ("word-ladder", "Word Ladder", "Hard", "Graphs"),
    ("network-delay-time", "Network Delay Time", "Medium", "Graphs"),
    ("graph-valid-tree", "Graph Valid Tree", "Medium", "Graphs"),
    ("climbing-stairs", "Climbing Stairs", "Easy", "Dynamic Programming"),
    ("house-robber", "House Robber", "Medium", "Dynamic Programming"),
    ("coin-change", "Coin Change", "Medium", "Dynamic Programming"),
    ("longest-increasing-subsequence", "Longest Increasing Subsequence", "Medium", "Dynamic Programming"),
    ("word-break", "Word Break", "Medium", "Dynamic Programming"),
    ("decode-ways", "Decode Ways", "Medium", "Dynamic Programming"),
    ("unique-paths", "Unique Paths", "Medium", "Dynamic Programming"),
    ("edit-distance", "Edit Distance", "Hard", "Dynamic Programming"),
]

SEED_QUESTIONS: list[tuple[str, int, str, list[str], str, str]] = [
    # English
    ("Grammar", 1, "Choose the correct sentence.", ["She has lived here for five years.", "She have lived here for five years.", "She living here for five years.", "She live here since five years."], "She has lived here for five years.", "The present perfect describes an action continuing to the present."),
    ("Grammar", 2, "Choose the correct sentence.", ["Neither answer is correct.", "Neither answers are correct.", "Neither answer are correct.", "Neither of answer is correct."], "Neither answer is correct.", "Neither is singular in formal usage."),
    ("Grammar", 2, "Complete: If I ___ earlier, I would have called.", ["had known", "know", "have known", "will know"], "had known", "This is a third conditional sentence."),
    ("Grammar", 1, "Choose the correct article: She is ___ honest engineer.", ["a", "an", "the", "no article"], "an", "Honest begins with a vowel sound."),
    ("Grammar", 3, "Choose the correctly punctuated sentence.", ["After the meeting, we reviewed the notes.", "After the meeting we, reviewed the notes.", "After, the meeting we reviewed the notes.", "After the meeting we reviewed, the notes."], "After the meeting, we reviewed the notes.", "A comma follows the introductory phrase."),
    ("Vocabulary", 1, "What does concise mean?", ["Brief and clear", "Loud and forceful", "Difficult to understand", "Very old"], "Brief and clear", "Concise writing uses few words without losing meaning."),
    ("Vocabulary", 2, "What is an antonym of scarce?", ["Rare", "Abundant", "Small", "Hidden"], "Abundant", "Scarce means limited or hard to find."),
    ("Vocabulary", 2, "What does mitigate mean?", ["To make less severe", "To measure exactly", "To repeat loudly", "To remove entirely"], "To make less severe", "Mitigate means reduce the impact or severity."),
    ("Vocabulary", 3, "What is the closest meaning of ambiguous?", ["Open to more than one interpretation", "Extremely fast", "Completely false", "Easy to verify"], "Open to more than one interpretation", "Ambiguous wording permits multiple readings."),
    ("Reading Comprehension", 2, "Passage: A team reduced build time by caching unchanged dependencies. What was the direct benefit?", ["Lower build latency", "More source files", "Higher memory errors", "Fewer tests"], "Lower build latency", "Caching avoided repeated dependency work."),
    ("Reading Comprehension", 3, "Passage: Maya compared two approaches on accuracy and cost before choosing one. Which quality did she demonstrate?", ["Trade-off analysis", "Guessing", "Avoidance", "Memorization"], "Trade-off analysis", "She evaluated competing benefits and costs."),
    ("Sentence Correction", 2, "Choose the best revision: The results was useful.", ["The results were useful.", "The results is useful.", "The result were useful.", "The results be useful."], "The results were useful.", "Results is plural and takes were."),
    ("Sentence Correction", 2, "Choose the best revision: She is good in solving problems.", ["She is good at solving problems.", "She is good on solving problems.", "She good at solve problems.", "She is good to solving problems."], "She is good at solving problems.", "Good at is the standard collocation."),
    ("Usage and Style", 1, "Which sentence uses active voice?", ["The engineer fixed the bug.", "The bug was fixed by the engineer.", "The bug had been fixed.", "The fix was completed."], "The engineer fixed the bug.", "The subject performs the action."),
    ("Usage and Style", 2, "Which word best signals contrast?", ["However", "Therefore", "Similarly", "Because"], "However", "However introduces a contrast."),
    # DSA
    ("Arrays & Strings", 1, "What does this print? a = [1, 2, 3]; print(a[-1])", ["1", "2", "3", "Error"], "3", "Negative index -1 selects the last item."),
    ("Arrays & Strings", 2, "What is the complexity? for x in items: print(x)", ["O(1)", "O(log n)", "O(n)", "O(n^2)"], "O(n)", "The loop visits each item once."),
    ("Hashing", 2, "What is the average time complexity of key lookup in a well-distributed Hash Map?", ["O(1)", "O(log n)", "O(n)", "O(n^2)"], "O(1)", "Hashing allows direct index lookup in constant average time O(1)."),
    ("Trees", 2, "What is the worst-case time complexity of searching in a balanced Binary Search Tree?", ["O(log n)", "O(1)", "O(n)", "O(n log n)"], "O(log n)", "A balanced BST maintains height O(log n), guaranteeing logarithmic search time."),
    ("Graphs", 3, "Which algorithm is optimal for finding the shortest path in a graph with non-negative edge weights?", ["Dijkstra's Algorithm", "Bellman-Ford", "Kruskal's Algorithm", "Floyd-Warshall"], "Dijkstra's Algorithm", "Dijkstra's greedy algorithm finds single-source shortest paths in non-negative weighted graphs."),
    ("Dynamic Programming", 3, "Which sorting algorithm guarantees O(n log n) time complexity in all cases (worst, average, best)?", ["Merge Sort", "Quick Sort", "Selection Sort", "Bubble Sort"], "Merge Sort", "Merge sort consistently divides into halves and merges in O(n log n) time."),
    # CS Core
    ("Operating Systems", 3, "Which page-replacement algorithm is guaranteed to minimize page faults over any reference string?", ["Optimal (MIN)", "FIFO", "LRU", "Clock"], "Optimal (MIN)", "Optimal replaces the page that will not be referenced for the longest duration in the future."),
    ("Operating Systems", 2, "Which condition is NOT one of Coffman's four necessary conditions for deadlock?", ["Preemption", "Mutual exclusion", "Hold and wait", "Circular wait"], "Preemption", "Deadlock requires No Preemption; if preemption is allowed, deadlock cannot persist."),
    ("DBMS", 2, "Which normal form eliminates transitive dependencies in a relational database?", ["Third Normal Form (3NF)", "First Normal Form (1NF)", "Second Normal Form (2NF)", "Boyce-Codd Normal Form (BCNF)"], "Third Normal Form (3NF)", "3NF requires no non-prime attribute to be transitively dependent on any candidate key."),
    ("DBMS", 2, "In SQL, which clause filters aggregated group results?", ["HAVING", "WHERE", "GROUP BY", "ORDER BY"], "HAVING", "HAVING filters groups after aggregation, while WHERE filters individual rows before aggregation."),
    ("Computer Networks", 2, "Which protocol provides reliable, connection-oriented data transfer at the Transport layer?", ["TCP", "UDP", "IP", "ICMP"], "TCP", "TCP provides flow control, error checking, and retransmission for reliable delivery."),
    ("OOP", 2, "In Object-Oriented Programming, what is method overriding?", ["A subclass providing a specific implementation of a method defined in its superclass", "Defining multiple methods with the same name and different parameters", "Restricting direct access to an object's internal fields", "Instantiating an abstract class directly"], "A subclass providing a specific implementation of a method defined in its superclass", "Method overriding allows a derived class to provide a specific implementation of an inherited method."),
    ("Compiler Design", 3, "Which phase of a compiler converts a stream of characters into tokens?", ["Lexical Analysis", "Syntax Analysis", "Semantic Analysis", "Code Generation"], "Lexical Analysis", "The lexer scans source characters and groups them into meaningful tokens."),
    # Aptitude
    ("Number System", 2, "If the sum of three consecutive even integers is 48, what is the smallest of these integers?", ["14", "12", "16", "18"], "14", "Let integers be n, n+2, n+4. 3n + 6 = 48 => 3n = 42 => n = 14."),
    ("Number System", 3, "What is the remainder when 7^2021 is divided by 100?", ["7", "1", "43", "49"], "7", "7^4 = 2401 ≡ 1 (mod 100). 2021 = 4 * 505 + 1 => 7^2021 ≡ 7 (mod 100)."),
    ("Percentages", 2, "A price increases by 20% and then decreases by 20%. What is the net percentage change?", ["4% decrease", "0% change", "4% increase", "2% decrease"], "4% decrease", "1.20 * 0.80 = 0.96, which is a 4% net decrease."),
    ("Profit & Loss", 2, "A shopkeeper sells an article for $120, making a profit of 20%. What was the cost price?", ["$100", "$96", "$105", "$110"], "$100", "Cost price = Selling price / (1 + profit_rate) = 120 / 1.20 = $100."),
    ("Time & Work", 2, "A can complete a piece of work in 10 days and B in 15 days. How many days will they take together?", ["6 days", "5 days", "7.5 days", "8 days"], "6 days", "Combined rate = 1/10 + 1/15 = 5/30 = 1/6 work/day => 6 days."),
    ("Averages", 1, "The average of five numbers is 12. If one of the numbers is 18, what is the sum of the remaining four?", ["42", "36", "48", "60"], "42", "Total sum = 5 * 12 = 60. Remaining sum = 60 - 18 = 42."),
    # System Design & HR
    ("Caching", 2, "What does a cache primarily optimize?", ["Storage size", "Latency", "Security", "Pricing"], "Latency", "A cache reduces repeated access latency for hot data."),
    ("Scalability", 2, "Which technique distributes incoming requests across multiple backend servers?", ["Load Balancing", "Vertical Partitioning", "Normalization", "Static Linking"], "Load Balancing", "Load balancers distribute client traffic across healthy server instances."),
    ("API Design", 2, "Which HTTP method is idempotent and typically used to replace a resource?", ["PUT", "POST", "CONNECT", "PATCH"], "PUT", "Repeated identical PUT requests result in the same server state."),
    ("Self Introduction", 1, "Which response is best for a self introduction?", ["I am good", "I am a software engineer focused on DSA and product thinking.", "Not sure", "No answer"], "I am a software engineer focused on DSA and product thinking.", "A strong self-introduction ties the candidate to skills and goals."),
]


@dataclass
class SQLiteResponse:
    data: list[dict[str, Any]]


def _validate_identifier(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"Invalid SQL identifier: {name}")
    return name


def _serialize_value(table: str, col: str, value: Any) -> Any:
    if value is None:
        return None
    if col in JSON_COLUMNS.get(table, set()) or isinstance(value, (dict, list)):
        return json.dumps(value)
    if col in BOOL_COLUMNS.get(table, set()) or isinstance(value, bool):
        return 1 if bool(value) else 0
    return value


def _deserialize_row(table: str, row: dict[str, Any]) -> dict[str, Any]:
    json_cols = JSON_COLUMNS.get(table, set())
    bool_cols = BOOL_COLUMNS.get(table, set())
    parsed: dict[str, Any] = {}
    for key, val in row.items():
        if key in json_cols and isinstance(val, str):
            try:
                parsed[key] = json.loads(val)
            except ValueError:
                parsed[key] = val
        elif key in bool_cols and val is not None:
            parsed[key] = bool(val)
        else:
            parsed[key] = val
    return parsed


def _parse_select_spec(spec: str) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """Split PostgREST select string into base columns and embedded relations."""
    base_cols: list[str] = []
    embeds: list[tuple[str, list[str]]] = []
    tokens: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in spec:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            token = "".join(buf).strip()
            if token:
                tokens.append(token)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        tokens.append(tail)

    for token in tokens:
        match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\(([^)]*)\)", token)
        if match:
            rel_table = _validate_identifier(match.group(1))
            rel_cols = [c.strip() for c in match.group(2).split(",") if c.strip()]
            embeds.append((rel_table, rel_cols or ["*"]))
        else:
            base_cols.append("*" if token == "*" else _validate_identifier(token))

    if not base_cols:
        base_cols = ["*"]
    return base_cols, embeds


class SQLiteTableQuery:
    def __init__(self, client: SQLiteClient, table: str) -> None:
        self._client = client
        self._table = _validate_identifier(table)
        self._op: str = "select"
        self._select_spec: str = "*"
        self._filters: list[tuple[str, str, Any]] = []
        self._orders: list[tuple[str, bool]] = []
        self._limit: int | None = None
        self._range: tuple[int, int] | None = None
        self._payload: Any = None
        self._on_conflict: str | None = None

    def select(self, columns: str = "*") -> SQLiteTableQuery:
        self._op = "select"
        self._select_spec = columns or "*"
        return self

    def insert(self, data: dict[str, Any] | list[dict[str, Any]]) -> SQLiteTableQuery:
        self._op = "insert"
        self._payload = data
        return self

    def upsert(
        self,
        data: dict[str, Any] | list[dict[str, Any]],
        on_conflict: str | None = None,
    ) -> SQLiteTableQuery:
        self._op = "upsert"
        self._payload = data
        self._on_conflict = on_conflict
        return self

    def update(self, data: dict[str, Any]) -> SQLiteTableQuery:
        self._op = "update"
        self._payload = data
        return self

    def delete(self) -> SQLiteTableQuery:
        self._op = "delete"
        return self

    def eq(self, column: str, value: Any) -> SQLiteTableQuery:
        self._filters.append(("eq", _validate_identifier(column), value))
        return self

    def neq(self, column: str, value: Any) -> SQLiteTableQuery:
        self._filters.append(("neq", _validate_identifier(column), value))
        return self

    def in_(self, column: str, values: list[Any] | tuple[Any, ...] | set[Any]) -> SQLiteTableQuery:
        self._filters.append(("in", _validate_identifier(column), list(values)))
        return self

    def gte(self, column: str, value: Any) -> SQLiteTableQuery:
        self._filters.append(("gte", _validate_identifier(column), value))
        return self

    def lte(self, column: str, value: Any) -> SQLiteTableQuery:
        self._filters.append(("lte", _validate_identifier(column), value))
        return self

    def ilike(self, column: str, pattern: str) -> SQLiteTableQuery:
        self._filters.append(("ilike", _validate_identifier(column), pattern))
        return self

    def order(self, column: str, desc: bool = False) -> SQLiteTableQuery:
        self._orders.append((_validate_identifier(column), desc))
        return self

    def limit(self, count: int) -> SQLiteTableQuery:
        self._limit = count
        return self

    def range(self, start: int, end: int) -> SQLiteTableQuery:
        self._range = (start, end)
        return self

    def _build_where(self) -> tuple[str, list[Any]]:
        if not self._filters:
            return "", []
        clauses: list[str] = []
        params: list[Any] = []
        for op, col, val in self._filters:
            if op == "eq":
                if val is None:
                    clauses.append(f"{col} IS NULL")
                else:
                    clauses.append(f"{col} = ?")
                    params.append(_serialize_value(self._table, col, val))
            elif op == "neq":
                if val is None:
                    clauses.append(f"{col} IS NOT NULL")
                else:
                    clauses.append(f"{col} != ?")
                    params.append(_serialize_value(self._table, col, val))
            elif op == "gte":
                clauses.append(f"{col} >= ?")
                params.append(val)
            elif op == "lte":
                clauses.append(f"{col} <= ?")
                params.append(val)
            elif op == "ilike":
                clauses.append(f"LOWER({col}) LIKE LOWER(?)")
                params.append(val)
            elif op == "in":
                if not val:
                    clauses.append("1 = 0")
                else:
                    placeholders = ", ".join("?" for _ in val)
                    clauses.append(f"{col} IN ({placeholders})")
                    params.extend(_serialize_value(self._table, col, item) for item in val)
        return " WHERE " + " AND ".join(clauses), params

    def execute(self) -> SQLiteResponse:
        with self._client.lock:
            if self._op == "select":
                return self._execute_select()
            if self._op == "insert":
                return self._execute_insert(upsert=False)
            if self._op == "upsert":
                return self._execute_insert(upsert=True)
            if self._op == "update":
                return self._execute_update()
            if self._op == "delete":
                return self._execute_delete()
            raise ValueError(f"Unsupported operation: {self._op}")

    def _execute_select(self) -> SQLiteResponse:
        base_cols, embeds = _parse_select_spec(self._select_spec)
        col_sql = "*" if "*" in base_cols else ", ".join(base_cols)
        if embeds and "*" not in base_cols:
            for rel_table, _ in embeds:
                fk = FOREIGN_KEY_MAP.get((self._table, rel_table))
                if fk and fk[0] not in base_cols:
                    col_sql = f"{col_sql}, {fk[0]}"

        where_sql, params = self._build_where()
        sql = f"SELECT {col_sql} FROM {self._table}{where_sql}"

        if self._orders:
            order_parts = [f"{col} {'DESC' if desc else 'ASC'}" for col, desc in self._orders]
            sql += " ORDER BY " + ", ".join(order_parts)

        if self._range is not None:
            start, end = self._range
            count = max(0, end - start + 1)
            sql += f" LIMIT {int(count)} OFFSET {int(max(0, start))}"
        elif self._limit is not None:
            sql += f" LIMIT {int(self._limit)}"

        cursor = self._client.conn.execute(sql, params)
        raw_rows = [dict(row) for row in cursor.fetchall()]
        rows = [_deserialize_row(self._table, row) for row in raw_rows]

        for rel_table, rel_cols in embeds:
            fk = FOREIGN_KEY_MAP.get((self._table, rel_table))
            if not fk or not rows:
                continue
            local_col, remote_col = fk
            ids = list({row[local_col] for row in rows if row.get(local_col) is not None})
            if not ids:
                for row in rows:
                    row[rel_table] = None
                continue
            rel_col_sql = "*" if "*" in rel_cols else ", ".join([remote_col] + [c for c in rel_cols if c != remote_col])
            placeholders = ", ".join("?" for _ in ids)
            rel_cursor = self._client.conn.execute(
                f"SELECT {rel_col_sql} FROM {rel_table} WHERE {remote_col} IN ({placeholders})",
                ids,
            )
            rel_map = {
                item[remote_col]: _deserialize_row(rel_table, dict(item))
                for item in rel_cursor.fetchall()
            }
            for row in rows:
                ref_val = row.get(local_col)
                rel_obj = rel_map.get(ref_val)
                if rel_obj and "*" not in rel_cols:
                    rel_obj = {k: v for k, v in rel_obj.items() if k in rel_cols}
                row[rel_table] = rel_obj

        return SQLiteResponse(data=rows)

    def _prepare_row(self, item: dict[str, Any]) -> dict[str, Any]:
        row = dict(item)
        if self._table in AUTO_ID_TABLES and not row.get("id"):
            row["id"] = str(uuid4())
        ts_col = AUTO_TIMESTAMP_COLUMN.get(self._table)
        if ts_col and not row.get(ts_col):
            row[ts_col] = datetime.now(timezone.utc).isoformat()
        return row

    def _execute_insert(self, upsert: bool) -> SQLiteResponse:
        items = self._payload if isinstance(self._payload, list) else [self._payload]
        if not items:
            return SQLiteResponse(data=[])

        saved_rows: list[dict[str, Any]] = []
        with self._client.conn:
            for raw_item in items:
                row = self._prepare_row(raw_item)
                cols = [_validate_identifier(c) for c in row.keys()]
                placeholders = ", ".join("?" for _ in cols)
                values = [_serialize_value(self._table, c, row[c]) for c in cols]
                col_list = ", ".join(cols)

                if upsert:
                    conflict_cols = [
                        _validate_identifier(c.strip())
                        for c in (self._on_conflict or "id").split(",")
                        if c.strip()
                    ]
                    conflict_target = ", ".join(conflict_cols)
                    update_cols = [c for c in cols if c not in conflict_cols]
                    if update_cols:
                        set_clause = ", ".join(f"{c} = excluded.{c}" for c in update_cols)
                        sql = (
                            f"INSERT INTO {self._table} ({col_list}) VALUES ({placeholders}) "
                            f"ON CONFLICT({conflict_target}) DO UPDATE SET {set_clause}"
                        )
                    else:
                        sql = (
                            f"INSERT INTO {self._table} ({col_list}) VALUES ({placeholders}) "
                            f"ON CONFLICT({conflict_target}) DO NOTHING"
                        )
                else:
                    sql = f"INSERT INTO {self._table} ({col_list}) VALUES ({placeholders})"

                self._client.conn.execute(sql, values)
                saved_rows.append(self._fetch_single_after_write(row, upsert))

        return SQLiteResponse(data=saved_rows)

    def _fetch_single_after_write(self, row: dict[str, Any], upsert: bool) -> dict[str, Any]:
        if upsert and self._on_conflict:
            conflict_cols = [
                _validate_identifier(c.strip())
                for c in self._on_conflict.split(",")
                if c.strip()
            ]
            if all(col in row for col in conflict_cols):
                where = " AND ".join(f"{col} = ?" for col in conflict_cols)
                vals = [_serialize_value(self._table, col, row[col]) for col in conflict_cols]
                fetched = self._client.conn.execute(
                    f"SELECT * FROM {self._table} WHERE {where} LIMIT 1",
                    vals,
                ).fetchone()
                if fetched:
                    return _deserialize_row(self._table, dict(fetched))
        if "id" in row:
            fetched = self._client.conn.execute(
                f"SELECT * FROM {self._table} WHERE id = ? LIMIT 1",
                [row["id"]],
            ).fetchone()
            if fetched:
                return _deserialize_row(self._table, dict(fetched))
        return _deserialize_row(self._table, row)

    def _execute_update(self) -> SQLiteResponse:
        if not self._payload:
            return SQLiteResponse(data=[])
        where_sql, where_params = self._build_where()
        cols = [_validate_identifier(c) for c in self._payload.keys()]
        set_clause = ", ".join(f"{c} = ?" for c in cols)
        set_params = [_serialize_value(self._table, c, self._payload[c]) for c in cols]

        with self._client.conn:
            matched = self._client.conn.execute(
                f"SELECT rowid FROM {self._table}{where_sql}",
                where_params,
            ).fetchall()
            rowids = [r[0] for r in matched]
            if not rowids:
                return SQLiteResponse(data=[])
            self._client.conn.execute(
                f"UPDATE {self._table} SET {set_clause}{where_sql}",
                set_params + where_params,
            )
            placeholders = ", ".join("?" for _ in rowids)
            updated = self._client.conn.execute(
                f"SELECT * FROM {self._table} WHERE rowid IN ({placeholders})",
                rowids,
            ).fetchall()
        return SQLiteResponse(data=[_deserialize_row(self._table, dict(r)) for r in updated])

    def _execute_delete(self) -> SQLiteResponse:
        where_sql, where_params = self._build_where()
        with self._client.conn:
            existing = self._client.conn.execute(
                f"SELECT * FROM {self._table}{where_sql}",
                where_params,
            ).fetchall()
            self._client.conn.execute(
                f"DELETE FROM {self._table}{where_sql}",
                where_params,
            )
        return SQLiteResponse(data=[_deserialize_row(self._table, dict(r)) for r in existing])


class SQLiteClient:
    """Drop-in local SQLite client exposing a Supabase/PostgREST-compatible query builder."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA busy_timeout=5000")
            self.conn.executescript(SCHEMA_SQL)
            self._seed_defaults()

    def table(self, name: str) -> SQLiteTableQuery:
        return SQLiteTableQuery(self, name)

    def _seed_defaults(self) -> None:
        with self.conn:
            cols = {
                row["name"]
                for row in self.conn.execute("PRAGMA table_info(interview_sessions)").fetchall()
            }
            if "current_question" not in cols:
                self.conn.execute("ALTER TABLE interview_sessions ADD COLUMN current_question TEXT")

            topic_count = self.conn.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
            topic_id_by_name: dict[str, str] = {}
            if topic_count == 0:
                for name, category in SEED_TOPICS:
                    tid = str(uuid4())
                    self.conn.execute(
                        "INSERT INTO topics (id, name, category, parent_id) VALUES (?, ?, ?, NULL)",
                        (tid, name, category),
                    )
                    topic_id_by_name[name] = tid
            else:
                for row in self.conn.execute("SELECT id, name FROM topics").fetchall():
                    topic_id_by_name[row["name"]] = row["id"]

            problem_count = self.conn.execute("SELECT COUNT(*) FROM coding_problems").fetchone()[0]
            if problem_count == 0:
                for slug, title, difficulty, topic_name in SEED_CODING_PROBLEMS:
                    tid = topic_id_by_name.get(topic_name)
                    if not tid:
                        continue
                    self.conn.execute(
                        "INSERT OR IGNORE INTO coding_problems (id, leetcode_slug, title, difficulty, topic_id, added_by_admin) "
                        "VALUES (?, ?, ?, ?, ?, 1)",
                        (str(uuid4()), slug, title, difficulty, tid),
                    )

            question_count = self.conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
            if question_count == 0:
                for topic_name, difficulty, body, options, answer, explanation in SEED_QUESTIONS:
                    tid = topic_id_by_name.get(topic_name)
                    if not tid:
                        continue
                    self.conn.execute(
                        "INSERT INTO questions (id, topic_id, difficulty, type, body, options, answer, explanation) "
                        "VALUES (?, ?, ?, 'mcq', ?, ?, ?, ?)",
                        (str(uuid4()), tid, difficulty, body, json.dumps(options), answer, explanation),
                    )


_CLIENT_CACHE: dict[str, SQLiteClient] = {}
_CACHE_LOCK = threading.Lock()


def get_sqlite_client(db_path: str | Path) -> SQLiteClient:
    resolved = str(Path(db_path).resolve()) if str(db_path) != ":memory:" else ":memory:"
    with _CACHE_LOCK:
        client = _CLIENT_CACHE.get(resolved)
        if client is None:
            client = SQLiteClient(db_path)
            _CLIENT_CACHE[resolved] = client
        return client
