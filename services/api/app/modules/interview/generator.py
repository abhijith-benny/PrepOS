from __future__ import annotations

import json
import logging
import os
import random
import re
from typing import Any
import httpx

from app.core.config import settings

logger = logging.getLogger("interview.generator")

TECHNICAL_QUESTIONS: dict[str, list[dict[str, str]]] = {
    "DSA": [
        {
            "topic": "Data Structures & Algorithms",
            "question": "How would you detect and remove a cycle in a singly linked list? Explain the time and space complexity.",
            "hint": "Think about Floyd's Cycle-Finding algorithm (tortoise and hare).",
            "model_answer": "Use Floyd's cycle detection with slow and fast pointers moving at 1x and 2x speeds. If they meet, a cycle exists. Reset slow to head, advance both at 1x to find the cycle start, and set the preceding node's next to null. Time complexity is O(N) and space complexity is O(1).",
        },
        {
            "topic": "Data Structures & Algorithms",
            "question": "Explain how you would find the median of two sorted arrays of different sizes in O(log(min(N, M))) time.",
            "hint": "Consider binary search on the partition cut of the smaller array.",
            "model_answer": "Binary search on the smaller array's partition index. Ensure that maxLeftX <= minRightY and maxLeftY <= minRightX. If total length is odd, median is max(maxLeftX, maxLeftY); if even, average of max(lefts) and min(rights).",
        },
        {
            "topic": "Data Structures & Algorithms",
            "question": "What is the difference between BFS and DFS in graph traversal, and when would you prefer Dijkstra's algorithm over standard BFS?",
            "hint": "Think about queue vs stack, shortest path in unweighted vs weighted graphs.",
            "model_answer": "BFS traverses level-by-level using a queue, finding shortest path in unweighted graphs in O(V+E). DFS explores as deep as possible using recursion/stack. When edges have non-negative weights, standard BFS fails to guarantee shortest paths, so Dijkstra's algorithm with a min-priority queue (O((V+E)logV)) is required.",
        },
        {
            "topic": "Data Structures & Algorithms",
            "question": "How would you implement an LRU (Least Recently Used) cache with O(1) time complexity for both get and put operations?",
            "hint": "Combine a Hash Map with a Doubly Linked List.",
            "model_answer": "Use a Hash Map mapping keys to Doubly Linked List nodes. On get, move the accessed node to the head. On put, update or insert at head, and if capacity is exceeded, evict the tail node and remove its key from the map.",
        },
        {
            "topic": "Data Structures & Algorithms",
            "question": "Given an array of integers, how do you find the maximum subarray sum in O(N) time? Explain Kadane's algorithm.",
            "hint": "Maintain current running sum and global maximum.",
            "model_answer": "Kadane's algorithm iterates through the array while maintaining current_max = max(num, current_max + num) and global_max = max(global_max, current_max). It solves the problem in single pass O(N) time and O(1) space.",
        },
    ],
    "System Design": [
        {
            "topic": "System Design",
            "question": "Design a URL shortening service like Bitly. How would you handle high write throughput and collisions in ID generation?",
            "hint": "Discuss Base62 encoding, distributed ID generators (like Snowflake or counter ranges), and caching layers.",
            "model_answer": "A distributed URL shortener uses a Key Generation Service or distributed sequence (e.g., Twitter Snowflake) encoded with Base62 (62^7 ~ 3.5 trillion URLs). Read requests are cached via Redis with LRU eviction. Relational or NoSQL store with (short_hash primary key, original_url, user_id, created_at).",
        },
        {
            "topic": "System Design",
            "question": "Explain the CAP theorem and describe how you would choose between CP and AP for an e-commerce checkout vs a social media feed.",
            "hint": "Discuss consistency vs availability during network partitions.",
            "model_answer": "CAP theorem states in the presence of a network partition (P), a distributed system must choose between Consistency (C) or Availability (A). For e-commerce checkout/inventory, CP is chosen to prevent double spending/overselling. For a social media feed, AP is chosen because displaying slightly stale posts is preferable over rejecting user traffic.",
        },
        {
            "topic": "System Design",
            "question": "How would you design a distributed rate limiter to protect backend APIs from abusive traffic?",
            "hint": "Compare Token Bucket vs Leaky Bucket and centralized Redis Lua scripts vs local token caches.",
            "model_answer": "Use Token Bucket or Sliding Window Log algorithm. In distributed environments, Redis with atomic Lua scripts tracks user/IP request counters with expiration TTLs to avoid race conditions. An API gateway evaluates rate limit headers (X-RateLimit-Remaining) before routing.",
        },
        {
            "topic": "System Design",
            "question": "How do you scale database reads and writes in a high-traffic web application? Discuss sharding and read replicas.",
            "hint": "Discuss primary-replica replication, read-write splitting, partition keys, and consistency caveats.",
            "model_answer": "Scale reads by provisioning read replicas and using connection pooling with read-write splitting. Scale writes by horizontally partitioning (sharding) data across independent databases using a consistent hashing algorithm on a chosen shard key.",
        },
    ],
    "Databases": [
        {
            "topic": "Databases & Storage",
            "question": "Explain what a B+ Tree index is and why databases prefer B+ Trees over Hash tables or Binary Search Trees for disk-based storage.",
            "hint": "Think about range queries, page block size, and fan-out.",
            "model_answer": "B+ Trees have high fan-out, reducing tree height and disk I/O operations per query. All data resides in leaf nodes linked sequentially, enabling efficient range scans (e.g. BETWEEN or inequalities), which Hash indexes cannot do. Binary Search Trees have small fan-out and unbalance easily.",
        },
        {
            "topic": "Databases & Storage",
            "question": "What are ACID properties, and how does Database Isolation Level affect concurrency phenomena like dirty reads and phantom reads?",
            "hint": "Define Atomicity, Consistency, Isolation, Durability, and standard ANSI isolation levels.",
            "model_answer": "ACID ensures reliable transactions. Isolation controls visibility of uncommitted work. Read Uncommitted allows dirty reads. Read Committed prevents dirty reads. Repeatable Read prevents non-repeatable reads using MVCC/snapshot isolation. Serializable prevents phantom reads by strict lock scheduling or optimistic serialization checks.",
        },
        {
            "topic": "Databases & Storage",
            "question": "When would you choose a Document/NoSQL database like MongoDB or Cassandra over a Relational SQL database like PostgreSQL?",
            "hint": "Discuss schema flexibility, horizontal write scaling, and joins vs denormalization.",
            "model_answer": "Choose relational databases for structured data requiring strong ACID compliance, complex relational queries, and foreign key integrity. Choose NoSQL when schema is polymorphic, writes must scale horizontally across clusters, or access patterns are key-value/document based.",
        },
    ],
    "Core CS & Operating Systems": [
        {
            "topic": "Operating Systems",
            "question": "What is the difference between a process and a thread, and how does inter-process communication (IPC) differ from inter-thread communication?",
            "hint": "Address virtual address spaces, PCB vs TCB, context switching cost, and shared memory vs pipes/sockets.",
            "model_answer": "A process has its own isolated address space, heap, file descriptors, and Process Control Block. A thread is an execution unit within a process sharing the same address space, heap, and code segment. Context switching threads is cheaper because TLB/page tables are preserved. IPC requires kernel primitives (pipes, sockets, shared memory), while threads communicate via shared memory with mutexes/locks.",
        },
        {
            "topic": "Concurrency & Networking",
            "question": "Explain what a Deadlock is, the four Coffman conditions necessary for deadlock to occur, and how to prevent it in multi-threaded programs.",
            "hint": "Mutual exclusion, Hold and wait, No preemption, Circular wait.",
            "model_answer": "Deadlock occurs when threads are blocked indefinitely waiting for resources held by each other. The four Coffman conditions are Mutual Exclusion, Hold & Wait, No Preemption, and Circular Wait. Prevent deadlocks by imposing a strict global acquisition order on locks to break circular wait.",
        },
    ],
}

HR_QUESTIONS: list[dict[str, str]] = [
    {
        "topic": "Behavioral & STAR",
        "question": "Tell me about a challenging technical project you worked on. What was your role, what obstacles did you encounter, and what was the outcome?",
        "hint": "Structure your answer using Situation, Task, Action, and Result (STAR).",
        "model_answer": "Use STAR format: Describe the specific context (Situation/Task), quantify your individual contribution (Action - specific technical decisions and tradeoffs), and provide measurable outcomes (Result - performance gains, test coverage, or stakeholder feedback).",
    },
    {
        "topic": "Conflict & Teamwork",
        "question": "Describe a situation where you had a strong disagreement with a teammate or peer regarding a technical design decision. How did you resolve it?",
        "hint": "Focus on data-driven discussion, active listening, and committing to team alignment.",
        "model_answer": "Highlight objective criteria: benchmarked prototypes, evaluated constraints against requirements, listened openly to understand their trade-offs, reached a consensus or agreed to disagree and commit, maintaining positive team rapport.",
    },
    {
        "topic": "Failure & Learning",
        "question": "Tell me about a time you made a mistake or failed to deliver something on time. What happened, how did you handle the situation, and what did you learn?",
        "hint": "Demonstrate accountability, proactive communication with stakeholders, and preventive systems created.",
        "model_answer": "Acknowledge the mistake without deflection, explain immediate mitigation steps (communicating early, rolling back, or prioritizing essentials), and describe systemic improvements implemented to ensure the issue never reoccurred.",
    },
    {
        "topic": "Prioritization & Pressure",
        "question": "How do you manage your time and prioritize when you have multiple competing deadlines or sudden scope changes?",
        "hint": "Mention frameworks like Eisenhower matrix, stakeholder alignment, and trade-off analysis.",
        "model_answer": "Categorize tasks by urgency and impact, communicate proactively with mentors or team leads to align expectations, break work into milestones, and deprioritize non-critical items transparently.",
    },
    {
        "topic": "Career Goals & Motivation",
        "question": "Why are you interested in this role and company, and where do you see your technical growth over the next 2-3 years?",
        "hint": "Connect your foundational skills and genuine curiosity with the team's engineering mission.",
        "model_answer": "Articulate alignment between your current skill set and the company's technical stack, expressing ambition to grow from an autonomous junior engineer into an owner of end-to-end features and architectural components.",
    },
    {
        "topic": "Adaptability & Ambiguity",
        "question": "Tell me about a time you were assigned a task with very ambiguous requirements or minimal documentation. How did you proceed?",
        "hint": "Highlight research, prototyping, asking targeted clarifying questions, and incremental validation.",
        "model_answer": "Explain how you formulated hypotheses, conducted initial investigation, created a minimal proof-of-concept, and scheduled a brief alignment sync with stakeholders with concrete proposals rather than open-ended questions.",
    },
]


class InterviewQuestionGenerator:
    """Generates dynamic and structured interview questions for technical and behavioral rounds."""

    @classmethod
    def generate_question(
        cls,
        round_type: str,
        target_role: str,
        turn_number: int,
        previous_feedback: str | None = None,
        past_questions: list[str] | None = None,
    ) -> dict[str, str]:
        # 1. Attempt dynamic question generation via available LLM (Groq -> Gemini -> OpenAI)
        groq_key = settings.groq_api_key or os.getenv("GROQ_API_KEY")
        gemini_key = settings.gemini_api_key or os.getenv("GEMINI_API_KEY")
        openai_key = settings.openai_api_key or os.getenv("OPENAI_API_KEY")

        for provider, key in [("groq", groq_key), ("gemini", gemini_key), ("openai", openai_key)]:
            if not key:
                continue
            try:
                dynamic_q = cls._generate_with_provider(
                    provider=provider,
                    api_key=key,
                    round_type=round_type,
                    target_role=target_role,
                    turn_number=turn_number,
                    previous_feedback=previous_feedback,
                    past_questions=past_questions,
                )
                if dynamic_q:
                    return dynamic_q
            except Exception as e:
                logger.warning("%s dynamic question generation failed, trying fallback: %s", provider, e)

        # 2. Curated Question Bank fallback with non-repeating selection
        return cls._generate_from_bank(
            round_type=round_type,
            turn_number=turn_number,
            previous_feedback=previous_feedback,
            past_questions=past_questions,
        )

    @classmethod
    def _parse_question_json(cls, raw_text: str) -> dict[str, str] | None:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        data = json.loads(cleaned)
        if data.get("question") and data.get("topic"):
            return {
                "topic": str(data["topic"]).strip(),
                "question": str(data["question"]).strip(),
                "hint": str(data.get("hint", "")).strip(),
                "model_answer": str(data.get("model_answer", "")).strip(),
            }
        return None

    @classmethod
    def _generate_with_provider(
        cls,
        provider: str,
        api_key: str,
        round_type: str,
        target_role: str,
        turn_number: int,
        previous_feedback: str | None = None,
        past_questions: list[str] | None = None,
    ) -> dict[str, str] | None:
        past_list = [q.strip() for q in (past_questions or []) if q and q.strip()]
        past_str = "\n".join(f"- {q}" for q in past_list) if past_list else "None (first question)"
        prev_fb = f"Candidate's previous feedback: {previous_feedback}" if previous_feedback else "First question of session."

        prompt = f"""You are an elite software engineering interviewer conducting a live placement mock interview for the role of '{target_role}'.
Round Type: {round_type} (either 'technical' or 'hr')
Interview Turn / Question Number: {turn_number}

Questions already asked in this session (CRITICAL: DO NOT repeat or ask variations of these):
{past_str}

Context from previous response:
{prev_fb}

Requirements:
1. Generate an authentic, realistic interview question specifically relevant to '{target_role}'.
2. If technical: Choose from Data Structures, Algorithms, System Design, Concurrency, API architecture, or practical system engineering suitable for '{target_role}'.
3. If HR: Choose from STAR behavioral situations (team friction, failure recovery, tight deadlines, leadership, ethics).
4. Provide a helpful 1-sentence hint for the student.
5. Provide a 2-3 sentence reference model answer highlighting key trade-offs, algorithms, or STAR structure.

Output valid JSON in this exact structure:
{{
  "topic": "<Specific concise topic name>",
  "question": "<The question text>",
  "hint": "<Helpful hint guiding the structure>",
  "model_answer": "<Concise reference answer covering key points>"
}}"""

        if provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                )
                if resp.status_code == 200:
                    raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    return cls._parse_question_json(raw_text)
            return None

        if provider == "openai":
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": "gpt-4o-mini",
                        "messages": [{"role": "user", "content": prompt}],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.75,
                    },
                )
                if resp.status_code == 200:
                    return cls._parse_question_json(resp.json()["choices"][0]["message"]["content"])
            return None

        groq_model = settings.groq_model or "openai/gpt-oss-120b"
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": groq_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.75,
                },
            )
            if resp.status_code == 200:
                return cls._parse_question_json(resp.json()["choices"][0]["message"]["content"])
        return None

    @classmethod
    def _generate_from_bank(
        cls,
        round_type: str,
        turn_number: int,
        previous_feedback: str | None = None,
        past_questions: list[str] | None = None,
    ) -> dict[str, str]:
        asked_set = {q.strip().lower() for q in (past_questions or []) if q}

        if round_type == "hr":
            candidates = [q for q in HR_QUESTIONS if q["question"].strip().lower() not in asked_set]
            if not candidates:
                candidates = HR_QUESTIONS
            selected = random.choice(candidates)
            return {
                "topic": selected["topic"],
                "question": selected["question"],
                "hint": selected.get("hint", ""),
                "model_answer": selected["model_answer"],
            }

        # For technical round, choose domain based on turn or unseen
        domains = list(TECHNICAL_QUESTIONS.keys())
        target_domain = domains[(turn_number - 1) % len(domains)]
        domain_pool = TECHNICAL_QUESTIONS.get(target_domain, TECHNICAL_QUESTIONS["DSA"])

        candidates = [q for q in domain_pool if q["question"].strip().lower() not in asked_set]
        if not candidates:
            all_tech = [q for d in TECHNICAL_QUESTIONS.values() for q in d]
            candidates = [q for q in all_tech if q["question"].strip().lower() not in asked_set]
        if not candidates:
            candidates = domain_pool

        selected = random.choice(candidates)
        context_hint = selected.get("hint", "")
        if previous_feedback and "improve" in previous_feedback.lower():
            context_hint = f"Focus on technical precision and trade-offs: {context_hint}"

        return {
            "topic": selected["topic"],
            "question": selected["question"],
            "hint": context_hint,
            "model_answer": selected["model_answer"],
        }
