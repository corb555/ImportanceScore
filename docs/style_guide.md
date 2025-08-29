### **Architectural Principles (Version 6.0)**

#### **Guiding Philosophy**

The overall goal is to create code that exceeds user expectations and is easily understood by both humans and AI code
generators. The architecture
must be designed to enhance **reusability**, **testability**, and **future extensibility**.

### **1. Core Architectural Principles**

These principles define the high-level approach to structuring the system and its components.

#### **A. Using the Right Paradigm**

Use a pragmatic approach to OOP, selecting the best tool for the problem at hand.

* **Encapsulation (OOP):** Use OOP when managing state or complex, multi-step logic. Encapsulate related data and behavior
  within classes. This is the preferred choice for components that have both internal data and a set of actions that
  operate on that data .
* **Composition over Inheritance:** To create flexible and loosely-coupled systems, build complex objects by *composing*
  them from simpler ones, rather than inheriting behavior from a  parent class.
* **Functional Pipelines (Functional Programming):** For data-centric workflows that involve a series of
  transformations (e.g., a data cleaning pipeline), model the process as a sequence of pure functions that receive and
  return data. This enhances predictability and testability.

#### **B. Requirements**

* **Clear Requirements** Ensure there are clear requirements using an iterative approach. Create requirements, build,
  refine, repeat.  Do not start coding or design without clear requirements.

#### **C. Component Design**

These principles guide the design of individual modules and classes.

* **Separation of Concerns (SoC):** Ensure every module, class, and function has a  well-defined responsibility.
  A focused module is naturally more concise (typically under 200 lines), easier to understand, and simpler to maintain.  As
  features are added, review whether a module, class or function has grown too much and needs refactoring.
* **Dependency Injection (DI):** A component must not create or fetch its own dependencies. Instead, pass them in through its 
  constructor or method parameters. This decouples the component from its environment and makes
  it highly testable.
* **Avoid Tramp Data:** Do not pass parameters through intermediate functions that don't use them. This is a  sign
  that the logic should be refactored, typically by encapsulating the shared data and the functions that need it into a
  class.

#### **C. System Structure and Data Flow**

These principles define how components are organized and interact.

* **Layered Architecture:** Structure the application in distinct layers, each with a clear role.
    1. **Orchestration Layer:** A top-level script  or dedicated orchestrator module whose sole job is to
       coordinate the workflow. It contains minimal business logic.
    2. **Service/Logic Layer:** The core components that implement the application's business logic (e.g., feature
       processing, model training).
    3. **Data Access Layer:** Components responsible for abstracting the details of reading from and writing to data
       sources.
* **Isolate Configuration:** The handling of configuration must be a distinct, separate concern.
    * **Argument Parsing:** Command-line arguments are parsed only at the entry point of the application (e.g., in
      `main()`).
    * **Configuration Loading:** A dedicated class or function is responsible for reading, validating, and providing
      access to configuration files. Core logic modules should never read these files directly.
* **Use Schema Validators:** For any human-edited configuration file (e.g., YAML, JSON), define and enforce a schema.
  The system must fail fast with a clear, user-friendly error message if the configuration is invalid.

#### **D. General Design Goals**

These are overarching goals to keep in mind throughout the design process.

* **Design for Testability:**  A system built with DI, SoC,
  and clear layers is inherently easier to test.
* **Apply Design Patterns:** Actively look for opportunities to solve problems with well-understood design patterns (
  e.g., Factory, Strategy, Builder), but avoid over-engineering.

**2. Formatting and Style:**

- **Naming:** Use specific and precise names for all packages, modules, classes, functions, and variables. Names must
  clearly convey the purpose and content of the object.  Avoid generic names except for very basic and obvious cases.
- **Comments:** Code should be self-documenting and directly readable.  However, for logic
  that is unavoidably complex or non-obvious, add detailed comments that explain the "why" behind each step.  Otherwise, 
  use inline comments sparingly, mainly as headers for blocks of code.
- **PEP 8:** Strictly follow PEP 8 for all code formatting.
- **Order:** The most important classes and functions should appear first and less important or utility functions should
  appear at the end in a module or class.
- **Docstrings:** Use Google-style docstrings for all modules, classes, and functions. Always include `Args:`,
  `Returns:`, and `Raises:` sections where applicable.
- **Type Hinting:** Use modern Python (3.10+) type hints for all function arguments, return values, and variables. Be
  explicit (e.g., `list[str]`, `dict[str, int]`).
- **Line Length:** Keep all lines to a maximum of 99 characters.
- **Ternary Operators:** Use ternary operators for simple, clear assignments. Avoid them for complex or nested
  conditions where a standard `if/else` block would be more readable.
- **List Comprehension:** List comprehension is a powerful tool. Use where appropriate. If it is complex or non-obvious
  add a comment explaining what is happening.
- **Trailing Commas:** Place a trailing comma on the last item of a list.  This makes adding and
  moving items easy and when an item is added or moved only that line shows up as a change.

**3. Language and Idioms:**

- **Python Version:** All code should be compatible with Python 3.10 and take advantage of modern language features
  where they improve clarity and performance.
- **Clarity:** Prioritize writing clear, self-documenting code. 

**4. Error Handling and Logging:**

- **Specific Exceptions:** Raise specific, built-in exceptions (e.g., `ValueError`, `FileNotFoundError`, `TypeError`) or
  custom exception classes instead of generic `Exception`.
- **Logging vs. Printing:**
    - **Library Code:** Reusable modules and classes should use the `logging` module for all diagnostics, warnings, and
      error reporting.
    - **Executable Scripts:** The main executable script may use `print()` to display user-facing output, status
      messages, and final results.

**5.  Libraries:**

- **Purposeful Usage:** Use well-established external libraries to simplify code, leverage robustly tested routines, and
  avoid reinventing the wheel.
- **Selection Criteria:** An external library should only be used if it is:
    1. Actively maintained and widely used.
    2. Stable and likely to be available for years to come.
    3. Easily installable via standard package managers like `pip`.
- **Library Creation:** If an internal module is generically useful it should be packaged and installed in PyPi. It 
can then be incorporated as another library. This leads to strong modular code and also has the benefit that others
can use it.

**6. AI Code Generation:**

* Complete Snippets: All code provided will be a complete, self-contained function, class, or module without placeholders in the middle.
* No Placeholders: Do not use placeholders in the middle of a function, class, or module. 
* Iterative Language: Every time you are about to use the word "final,"  deliberately rephrase it to describe the 
state of the code, not its permanence.
* Feature Removal: Do not remove, disable, bypass, or otherwise render inoperative any existing functionality
or features unless given an explicit and unambiguous request to do so. When refactoring or modifying 
code, the preservation of all existing capabilities is a primary requirement, equal in importance to 
implementing the requested change.
* Accurate Representation of Code:* not use the words "complete," "full," or any synonym to describe a file or code block that contains 
elided sections (e.g., # ..., ...).
  Only when a file is presented in its entirety, without omissions, it may be described as "the complete file."
  When a file is presented with omitted sections, it must be described with accurate and clear phrasing, such as:
  "Here is the updated [filename], some sections omitted:"
  "Here are the necessary changes for [filename], some sections omitted:"
  "Below is the [ClassName] class within [filename], some sections omitted:"

