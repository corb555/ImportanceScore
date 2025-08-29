### **Requirements Document: Text Feature Scoring**

**Version:** 1.0 (Final)
**Date:** August 15, 2025

#### **1. Introduction & Overview**

**1.1. Business Need:**
This document outlines the
requirements for a module that generates a numerical score from unstructured text fields (e.g., name, description).
This module generates a numerical feature that can be consumed by ML regressor models:

* **Weighted Linear Model (WLM):** The score is used as an input feature, to which the WLM applies a final weight.
* **Random Forest Regressor (RFR):** The score is used as a training feature for the machine learning model.

#### **2. Goals & Objectives**

* To transform unstructured, domain-specific text into a quantitative, numerical feature.
* To provide a simple, human-editable configuration system for defining scoring rules.
* To ensure the solution is performant enough to handle large datasets.
* To design a system that is extensible for future text-scoring methodologies.

#### **3. Scope**

* **In-Scope:**
    * A function that accepts a pandas DataFrame and a list of text columns to process.
    * Reading scoring rules from external YAML configuration files.
    * Calculating scores based on phrase matching.
    * Adding new score columns to the input DataFrame.

#### **4. Functional Requirements**

**FR1: Phrase-Based Scoring Engine**
The primary method for scoring shall be based on matching phrases defined in a configuration file.

* **FR1.1: Configuration:**
    * Scoring rules must be defined in human-readable YAML files.
    * The system shall locate a specific config file for each text column being processed.

* **FR1.2: Matching Logic:**
    * Phrase matching must be **case-insensitive**.
    * The matching logic should be based on **substring presence** (i.e., the phrase can appear anywhere in the text
      field).

* **FR1.3: Score Calculation Strategy:**
  The system must support multiple, configurable strategies for calculating the score when multiple phrases match within
  a single text field.
    * **(Default) Cumulative:** The score is the **sum** of the weights of all matching phrases. (e.g., "Yellowstone
      National Park" matching "National Park" (100) and "Park" (20) results in a score of 120).
    * **(Option) Highest Weight:** The score is the **single highest weight** among all matching phrases. (e.g., "
      Yellowstone National Park" would score 100).
    * **(Option) Longest Match:** The score is the weight associated with the **longest matching phrase**. (e.g., "
      National Park" wins over "Park").

#### **5. Non-Functional Requirements (NFRs)**

* **NFR1: Performance:** The system must be able to process a DataFrame of **500,000 rows** against a list of **500
  phrases** in a reasonable timeframe (target: under 20 seconds on average 2025 hardware).
* **NFR2: Usability:** The YAML configuration must be simple enough for non-developers (e.g., data analysts) to create
  and maintain.
* **NFR3: Extensibility:** The design should be modular to allow for the future addition of alternative text-scoring
  engines.

#### **6. Technical & Dependency Requirements**

These requirements govern the selection of any external libraries to ensure long-term stability.

* **TDR1: Installation:** Dependencies must be installable via standard package managers (e.g., `pip`) and declarable in
  a `requirements.txt` or `pyproject.toml` file.
* **TDR2: Project Longevity:** Dependencies must be mature, well-supported projects with a high probability of being
  actively maintained for a 10-year horizon.
* **TDR3: API Stability:** The library API should be stable, with a commitment to backward compatibility within major
  versions.
* **TDR4: Upgrade Path:** A clear and well-documented upgrade path for major versions must be available.
* **TDR5: Principle of Minimal Maintenance:** The primary goal is to minimize long-term maintenance. This is achieved
  by:
    1. Preferring existing, pre-approved project dependencies over adding new ones.
    2. If a new dependency is absolutely necessary, it must be focused, have a minimal API, be insulated from
       OS/hardware changes, and have few or no downstream dependencies of its own.

#### **7. Library Recommendation & Justification**

**7.1. Context:**
There are numerous libraries available for phrase matching.
An evaluation and benchmark were performed comparing  `scikit-learn` library against specialized libraries for phrase
matching. The benchmark focused on performance, implementation complexity, and adherence to the functional requirements.

**7.2. Recommendation:**
The recommended implementation is to use the **`FlashText`** library.

**7.3. Justification:**
The decision is based on the conclusive results of the performance benchmark and an evaluation of implementation
simplicity:

* **Overwhelming Performance:** Benchmark results demonstrated a significant performance advantage, with **FlashText
  executing approximately 10 times faster** than the `scikit-learn` alternative for this specific task. The total time
  of 2.5 seconds decisively meets and exceeds the performance requirement (NFR1).
* **Superior Readability and Simplicity:** The implementation using FlashText is more direct, intuitive, and readable.
  Its API is purpose-built for keyword extraction, leading to simpler, more maintainable code that directly reflects the
  functional requirements.
* **Acceptable Dependency Cost:** While the project prioritizes minimal dependencies (TDR5), the addition of FlashText
  is a justified exception. It is a single, lightweight library with **zero downstream dependencies** and a pure Python
  implementation, which eliminates compiler risk. The substantial gains in performance and code clarity outweigh the
  minimal cost of adding this well-behaved dependency.

**7.4. Adherence to Functional Requirements:**
FlashText's core algorithm is designed for the exact substring/keyword matching required by FR1.2 and FR1.3. It natively
and
efficiently handles the specified matching and scoring strategies (Cumulative, Highest Weight, Longest Match) without
the
need for complex configuration or workarounds, making it a perfect fit for the problem domain.