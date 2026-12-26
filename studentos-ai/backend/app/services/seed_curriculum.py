from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.career_portfolio import AptitudeCategory, AptitudeQuestion, InterviewQuestion
from app.models.codelab import (
    CodingProblem,
    Course,
    CourseModule,
    Lesson,
    ProgrammingLanguage,
    TestCase,
)
from app.models.mentor_projects import AssessmentQuestion, Skill, SkillAssessment, SkillCategory


def seed_curriculum_if_empty(db: Session) -> None:
    """
    Seed genuine educational curriculum catalog data (NO fake students, NO fake analytics,
    NO fake active internship openings). Completely idempotent.
    """
    _seed_languages(db)
    _seed_courses(db)
    _seed_coding_problems(db)
    _seed_skills(db)
    _seed_career_content(db)
    db.commit()


def _seed_languages(db: Session) -> None:
    if db.query(ProgrammingLanguage).count() > 0:
        return
    langs = [
        ProgrammingLanguage(
            slug="python", name="Python", compiler_id="python-3.14", judge0_language_id=71,
            starter_code='print("Hello from StudentOS AI!")\n', supports_remote_run=True,
        ),
        ProgrammingLanguage(
            slug="c", name="C", compiler_id="gcc-15", judge0_language_id=50,
            starter_code='#include <stdio.h>\nint main() {\n    printf("Hello from StudentOS AI!\\n");\n    return 0;\n}\n',
            supports_remote_run=True,
        ),
        ProgrammingLanguage(
            slug="cpp", name="C++", compiler_id="g++-15", judge0_language_id=54,
            starter_code='#include <iostream>\nusing namespace std;\nint main() {\n    cout << "Hello from StudentOS AI!" << endl;\n    return 0;\n}\n',
            supports_remote_run=True,
        ),
        ProgrammingLanguage(
            slug="java", name="Java", compiler_id="openjdk-25", judge0_language_id=62,
            starter_code='public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello from StudentOS AI!");\n    }\n}\n',
            supports_remote_run=True,
        ),
        ProgrammingLanguage(
            slug="javascript", name="JavaScript", compiler_id="nodejs-24", judge0_language_id=63,
            starter_code='console.log("Hello from StudentOS AI!");\n', supports_remote_run=True,
        ),
        ProgrammingLanguage(
            slug="sql", name="SQL", compiler_id="sqlite-3", judge0_language_id=82,
            starter_code="SELECT 'Hello from StudentOS AI!' AS greeting;\n", supports_remote_run=True,
        ),
        ProgrammingLanguage(
            slug="html", name="HTML", compiler_id=None, judge0_language_id=None,
            starter_code="<!DOCTYPE html>\n<html>\n  <body>\n    <h1>Hello, StudentOS AI!</h1>\n  </body>\n</html>\n",
            supports_remote_run=False,
        ),
        ProgrammingLanguage(
            slug="css", name="CSS", compiler_id=None, judge0_language_id=None,
            starter_code="body {\n  font-family: Inter, sans-serif;\n  color: #17164B;\n}\n",
            supports_remote_run=False,
        ),
    ]
    db.add_all(langs)


def _seed_courses(db: Session) -> None:
    if db.query(Course).count() > 0:
        return

    py_course = Course(
        slug="python-fundamentals",
        language_slug="python",
        title="Python Programming Fundamentals",
        description="Build rock-solid foundations in Python: variables, loops, functions, and data structures for college labs and interviews.",
        level="beginner",
        estimated_hours=8,
    )
    db.add(py_course)
    db.flush()

    m1 = CourseModule(course_id=py_course.id, title="Getting Started & Control Flow", order_index=1)
    db.add(m1)
    db.flush()

    db.add_all([
        Lesson(
            module_id=m1.id, title="Variables, Data Types & I/O", order_index=1,
            explanation="Variables store values in memory without needing explicit type declarations in Python. Core types include int, float, str, and bool.",
            objectives=["Declare variables cleanly", "Read user input using input()", "Convert strings to numbers with int()/float()"],
            syntax="name = input()\nage = int(input())\nprint(f'Hello {name}, age {age}')",
            code_example='student = "Arun"\nmarks = 92\nprint(f"{student} scored {marks}%")',
            expected_output="Arun scored 92%",
            common_mistakes=["Forgetting to convert input() from str to int before arithmetic", "Mixing tabs and spaces in indentation"],
            exercise_prompt="Read two integers from standard input and print their sum and product.",
            knowledge_check={
                "question": "What data type does input() always return in Python 3?",
                "options": ["int", "str", "float", "Depends on user input"],
                "correct_index": 1,
            },
        ),
        Lesson(
            module_id=m1.id, title="Conditionals & Loops", order_index=2,
            explanation="Use if/elif/else for branching logic and for/while loops to iterate over ranges and collections.",
            objectives=["Write clean if/elif/else branches", "Iterate with range(start, stop)", "Avoid infinite while loops"],
            syntax="for i in range(1, 6):\n    if i % 2 == 0:\n        print(i, 'even')",
            code_example="total = 0\nfor i in range(1, 6):\n    total += i\nprint(total)",
            expected_output="15",
            common_mistakes=["Off-by-one error: range(1, 5) stops at 4", "Using = instead of == inside conditions"],
            exercise_prompt="Print all even numbers between 1 and N.",
            knowledge_check={
                "question": "Which numbers does range(1, 4) yield?",
                "options": ["1, 2, 3, 4", "0, 1, 2, 3", "1, 2, 3", "2, 3, 4"],
                "correct_index": 2,
            },
        ),
        Lesson(
            module_id=m1.id, title="Functions & Time Complexity Basics", order_index=3,
            explanation="Functions break problems into reusable blocks. Always think about how runtime scales with input size n using Big-O notation.",
            objectives=["Define reusable functions with def", "Return values cleanly", "Recognize O(1), O(n), and O(n^2) loops"],
            syntax="def is_prime(n: int) -> bool:\n    if n < 2:\n        return False\n    for i in range(2, int(n**0.5) + 1):\n        if n % i == 0:\n            return False\n    return True",
            code_example="def square_sum(nums):\n    return sum(x * x for x in nums)\n\nprint(square_sum([1, 2, 3]))",
            expected_output="14",
            common_mistakes=["Printing inside a function instead of returning a value", "Mutating default list arguments"],
            exercise_prompt="Write a function that returns the factorial of a non-negative integer.",
            knowledge_check={
                "question": "What is the time complexity of a single loop running n times?",
                "options": ["O(1)", "O(log n)", "O(n)", "O(n^2)"],
                "correct_index": 2,
            },
        ),
    ])

    dsa_course = Course(
        slug="c-dsa-starter",
        language_slug="c",
        title="C & Data Structures Essentials",
        description="Core C programming and memory concepts tailored for Indian engineering university exams.",
        level="intermediate",
        estimated_hours=10,
    )
    db.add(dsa_course)
    db.flush()
    m2 = CourseModule(course_id=dsa_course.id, title="Arrays & Pointers", order_index=1)
    db.add(m2)
    db.flush()
    db.add(
        Lesson(
            module_id=m2.id, title="Arrays & Memory Layout in C", order_index=1,
            explanation="An array stores elements of the same type in contiguous memory locations, giving O(1) indexed access.",
            objectives=["Declare and initialize C arrays", "Traverse safely without buffer overflow", "Understand 0-based indexing"],
            syntax="int arr[5] = {10, 20, 30, 40, 50};",
            code_example='#include <stdio.h>\nint main() {\n    int a[4] = {2, 4, 6, 8};\n    int s = 0;\n    for (int i = 0; i < 4; i++) s += a[i];\n    printf("%d\\n", s);\n    return 0;\n}',
            expected_output="20",
            common_mistakes=["Accessing arr[n] when valid indices are 0 to n-1", "Forgetting to initialize sum variable to 0"],
            exercise_prompt="Find the maximum element in an array of N integers.",
            knowledge_check={
                "question": "What is the time complexity to read arr[i] in an array?",
                "options": ["O(1)", "O(log n)", "O(n)", "O(n log n)"],
                "correct_index": 0,
            },
        )
    )

    sql_course = Course(
        slug="sql-dbms-essentials",
        language_slug="sql",
        title="SQL & DBMS Query Mastery",
        description="Master SELECT, JOIN, GROUP BY, and indexing concepts essential for DBMS labs and placement interviews.",
        level="beginner",
        estimated_hours=6,
    )
    db.add(sql_course)
    db.flush()
    m3 = CourseModule(course_id=sql_course.id, title="Core Queries", order_index=1)
    db.add(m3)
    db.flush()
    db.add(
        Lesson(
            module_id=m3.id, title="Filtering, Grouping & Joins", order_index=1,
            explanation="Use WHERE to filter individual rows, GROUP BY to aggregate, and HAVING to filter aggregated groups.",
            objectives=["Write filtered SELECT queries", "Aggregate with COUNT/AVG/SUM", "Combine tables using INNER JOIN"],
            syntax="SELECT dept, COUNT(*) FROM students GROUP BY dept HAVING COUNT(*) > 10;",
            code_example="SELECT 'SQL Ready' AS status, 2 + 2 AS answer;",
            expected_output="SQL Ready|4",
            common_mistakes=["Using aggregate functions like COUNT() inside WHERE instead of HAVING", "Forgetting JOIN ON condition causing Cartesian products"],
            exercise_prompt="Query the top 3 departments by average student score.",
            knowledge_check={
                "question": "Which clause filters rows AFTER GROUP BY aggregation?",
                "options": ["WHERE", "ORDER BY", "HAVING", "DISTINCT"],
                "correct_index": 2,
            },
        )
    )


def _seed_coding_problems(db: Session) -> None:
    if db.query(CodingProblem).count() > 0:
        return

    p1 = CodingProblem(
        slug="sum-of-two-numbers",
        title="Sum of Two Numbers",
        topic="mathematics",
        difficulty="beginner",
        description="Read two space-separated integers a and b from standard input and print their sum.",
        input_format="A single line containing two integers a and b.",
        output_format="Print a single integer representing a + b.",
        constraints="-10^9 <= a, b <= 10^9",
        hints=["Read the line and split by whitespace.", "Convert both values to integers before adding."],
        explanation="Parse both integers from stdin and output their sum.",
        supported_languages=["python", "c", "cpp", "java", "javascript"],
        starter_code={
            "python": "a, b = map(int, input().split())\nprint(a + b)\n",
            "c": '#include <stdio.h>\nint main() {\n    long long a, b;\n    if (scanf("%lld %lld", &a, &b) == 2) printf("%lld\\n", a + b);\n    return 0;\n}\n',
            "cpp": "#include <iostream>\nusing namespace std;\nint main() {\n    long long a, b;\n    cin >> a >> b;\n    cout << a + b << endl;\n    return 0;\n}\n",
            "java": "import java.util.*;\npublic class Main {\n    public static void main(String[] args) {\n        Scanner sc = new Scanner(System.in);\n        System.out.println(sc.nextLong() + sc.nextLong());\n    }\n}\n",
            "javascript": 'const fs = require("fs");\nconst [a, b] = fs.readFileSync(0, "utf8").trim().split(/\\s+/).map(Number);\nconsole.log(a + b);\n',
        },
    )
    db.add(p1)
    db.flush()
    db.add_all([
        TestCase(problem_id=p1.id, input_data="3 5\n", expected_output="8", is_hidden=False, explanation="3 + 5 = 8", order_index=1),
        TestCase(problem_id=p1.id, input_data="-10 4\n", expected_output="-6", is_hidden=False, explanation="-10 + 4 = -6", order_index=2),
        TestCase(problem_id=p1.id, input_data="100000000 200000000\n", expected_output="300000000", is_hidden=True, order_index=3),
        TestCase(problem_id=p1.id, input_data="0 0\n", expected_output="0", is_hidden=True, order_index=4),
    ])

    p2 = CodingProblem(
        slug="palindrome-check",
        title="Valid Palindrome Word",
        topic="strings",
        difficulty="beginner",
        description="Given a single string s, print YES if it reads the same forward and backward (case-insensitive), otherwise print NO.",
        input_format="A single line containing string s.",
        output_format="Print YES or NO.",
        constraints="1 <= |s| <= 10^5",
        hints=["Convert the string to lowercase first.", "Compare s with its reverse s[::-1] or use two pointers."],
        explanation="Using two pointers from start and end checks palindrome in O(n) time and O(1) extra space.",
        supported_languages=["python", "javascript", "cpp", "java"],
        starter_code={
            "python": 's = input().strip().lower()\nprint("YES" if s == s[::-1] else "NO")\n',
            "javascript": 'const s = require("fs").readFileSync(0, "utf8").trim().toLowerCase();\nconsole.log(s === s.split("").reverse().join("") ? "YES" : "NO");\n',
        },
    )
    db.add(p2)
    db.flush()
    db.add_all([
        TestCase(problem_id=p2.id, input_data="Madam\n", expected_output="YES", is_hidden=False, order_index=1),
        TestCase(problem_id=p2.id, input_data="StudentOS\n", expected_output="NO", is_hidden=False, order_index=2),
        TestCase(problem_id=p2.id, input_data="RaceCar\n", expected_output="YES", is_hidden=True, order_index=3),
        TestCase(problem_id=p2.id, input_data="a\n", expected_output="YES", is_hidden=True, order_index=4),
    ])

    p3 = CodingProblem(
        slug="two-sum-indices",
        title="Two Sum Indices",
        topic="arrays",
        difficulty="intermediate",
        description="Given n, an array of n integers, and a target integer, print the 0-based indices i j (i < j) of the two numbers that add up to target.",
        input_format="Line 1: integer n.\nLine 2: n space-separated integers.\nLine 3: integer target.",
        output_format="Print two space-separated indices i j.",
        constraints="2 <= n <= 10^4. Exactly one valid pair exists.",
        hints=["Brute force checks all pairs in O(n^2).", "Use a hash map to store seen value -> index for O(n) time!"],
        explanation="Track each visited number in a dictionary; check whether (target - num) already exists.",
        supported_languages=["python", "javascript", "cpp", "java"],
        starter_code={
            "python": "n = int(input())\nnums = list(map(int, input().split()))\ntarget = int(input())\nseen = {}\nfor i, x in enumerate(nums):\n    if target - x in seen:\n        print(seen[target - x], i)\n        break\n    seen[x] = i\n",
        },
    )
    db.add(p3)
    db.flush()
    db.add_all([
        TestCase(problem_id=p3.id, input_data="4\n2 7 11 15\n9\n", expected_output="0 1", is_hidden=False, order_index=1),
        TestCase(problem_id=p3.id, input_data="3\n3 2 4\n6\n", expected_output="1 2", is_hidden=False, order_index=2),
        TestCase(problem_id=p3.id, input_data="5\n1 5 3 8 9\n12\n", expected_output="2 4", is_hidden=True, order_index=3),
    ])


def _seed_skills(db: Session) -> None:
    if db.query(SkillCategory).count() > 0:
        return
    categories = [
        ("programming", "Programming", "Core languages, OOP, and debugging."),
        ("web-dev", "Web Development", "HTML, CSS, JS, React, REST APIs."),
        ("ai-ml", "AI & Machine Learning", "Python ML stack, RAG, evaluation."),
        ("cloud", "Cloud & DevOps", "Git, Docker, CI/CD, Linux basics."),
        ("databases", "Databases", "SQL, schema design, indexing, transactions."),
        ("problem-solving", "Problem Solving & DSA", "Arrays, graphs, DP, complexity."),
        ("aptitude", "Aptitude", "Quant, logical, and verbal reasoning."),
        ("communication", "Communication & Interviews", "HR, technical explanations, resumes."),
    ]
    for slug, name, desc in categories:
        cat = SkillCategory(slug=slug, name=name, description=desc)
        db.add(cat)
        db.flush()
        db.add(Skill(category_id=cat.id, name=name, level_tags=["beginner", "intermediate", "advanced"]))

    a1 = SkillAssessment(
        category_slug="programming",
        title="Full-Stack & CS Readiness Check",
        description="A short diagnostic covering programming, SQL, web APIs, and problem solving to personalize your roadmap.",
        difficulty="beginner",
    )
    db.add(a1)
    db.flush()
    db.add_all([
        AssessmentQuestion(
            assessment_id=a1.id, skill_tag="DSA & Complexity",
            prompt="What is the worst-case time complexity of binary search on a sorted array of size n?",
            options=["O(1)", "O(log n)", "O(n)", "O(n log n)"], correct_index=1,
            explanation="Binary search halves the search interval on each step.",
        ),
        AssessmentQuestion(
            assessment_id=a1.id, skill_tag="Databases & SQL",
            prompt="Which constraint guarantees that every value in a column uniquely identifies a row and cannot be NULL?",
            options=["FOREIGN KEY", "INDEX", "PRIMARY KEY", "CHECK"], correct_index=2,
            explanation="PRIMARY KEY enforces uniqueness and NOT NULL.",
        ),
        AssessmentQuestion(
            assessment_id=a1.id, skill_tag="Web & APIs",
            prompt="Which HTTP status code indicates that a request lacked valid authentication credentials?",
            options=["200", "301", "401", "500"], correct_index=2,
            explanation="401 Unauthorized indicates missing or invalid authentication.",
        ),
        AssessmentQuestion(
            assessment_id=a1.id, skill_tag="Python & Programming",
            prompt="Which Python data structure gives average O(1) lookup by key?",
            options=["list", "tuple", "dict", "deque"], correct_index=2,
            explanation="Python dicts are implemented as hash tables.",
        ),
        AssessmentQuestion(
            assessment_id=a1.id, skill_tag="Security",
            prompt="Where should secret API keys (like Supabase secret key or AI keys) be stored?",
            options=["Frontend .env with VITE_ prefix", "Public GitHub README", "Server-only backend environment variables", "Browser localStorage"],
            correct_index=2,
            explanation="Privileged secrets must never be shipped to browser bundles or public repos.",
        ),
    ])


def _seed_career_content(db: Session) -> None:
    if db.query(AptitudeCategory).count() > 0:
        return
    cats = [
        ("quantitative", "Quantitative Aptitude", "Percentages, ratios, speed-time-distance, probability."),
        ("logical", "Logical Reasoning", "Number series, coding-decoding, syllogisms."),
        ("verbal", "Verbal Ability", "Grammar, reading comprehension, synonyms."),
        ("technical", "Technical Aptitude", "CS fundamentals, OS, networks, DBMS MCQs."),
    ]
    for slug, name, desc in cats:
        db.add(AptitudeCategory(slug=slug, name=name, description=desc))

    db.add_all([
        AptitudeQuestion(
            category_slug="quantitative", difficulty="easy",
            prompt="A student solves 30 out of 40 coding problems correctly. What is their accuracy percentage?",
            options=["65%", "70%", "75%", "80%"], correct_index=2,
            explanation="(30 / 40) × 100 = 75%.",
        ),
        AptitudeQuestion(
            category_slug="quantitative", difficulty="medium",
            prompt="If a train travels 180 km in 3 hours, what is its average speed in m/s?",
            options=["12.5 m/s", "16.67 m/s", "20 m/s", "60 m/s"], correct_index=1,
            explanation="180 / 3 = 60 km/h; 60 × (5/18) = 16.67 m/s.",
        ),
        AptitudeQuestion(
            category_slug="logical", difficulty="easy",
            prompt="Find the next number in the series: 2, 6, 12, 20, 30, ?",
            options=["38", "40", "42", "44"], correct_index=2,
            explanation="Differences are +4, +6, +8, +10, +12 -> 30 + 12 = 42.",
        ),
        AptitudeQuestion(
            category_slug="technical", difficulty="medium",
            prompt="Which scheduling algorithm can cause starvation of long processes?",
            options=["Round Robin", "First Come First Serve", "Shortest Job First (SJF)", "FIFO"], correct_index=2,
            explanation="Continuously arriving short jobs can starve longer jobs under SJF.",
        ),
    ])

    db.add_all([
        InterviewQuestion(
            category="hr", role="Software Engineer", difficulty="easy",
            prompt="Tell me about a challenging college project you built and what you learned from it.",
            guidance="Use the STAR method: Situation, Task, Action, Result. Focus on your specific contribution.",
        ),
        InterviewQuestion(
            category="technical", role="Backend Developer", difficulty="medium",
            prompt="How do you prevent SQL injection and IDOR vulnerabilities in a REST API?",
            guidance="Mention parameterized queries/ORMs, server-side ownership checks on every resource, and Row Level Security.",
        ),
        InterviewQuestion(
            category="programming", role="Software Engineer", difficulty="medium",
            prompt="Compare arrays and linked lists in terms of memory layout, insertion cost, and cache locality.",
            guidance="Arrays offer contiguous memory, O(1) indexing, and great cache locality; linked lists allow O(1) insertion given a pointer.",
        ),
    ])
