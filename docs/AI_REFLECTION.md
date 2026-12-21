
# Individual AI Reflections - T11 Mission Control

## Samantu Astrid Noemi - Member B

During the development of Mission Control, I used Claude as an AI assistant to support backend implementation, debugging and the interpretation of verification results. My main responsibilities involved test execution, timeout management, process supervision and evidence-based verdict classification.

One of the most important lessons from this project was that a successful exit code does not necessarily mean that a test passed. The original verification environments demonstrated several situations in which a runner could report success despite a failed check, a compilation error or incomplete execution.

The project testing also revealed problems involving hanging child processes, stale JUnit reports and incorrect working directories. These examples showed why AI-generated implementations need to be evaluated through realistic execution scenarios and fault-injection tests rather than accepted based on their appearance.

I consider the main value of AI assistance to be its ability to accelerate development and suggest alternative solutions. However, the responsibility for understanding the backend architecture, validating its behaviour and explaining the technical decisions remains with me.

This project helped me develop a better understanding of process management, timeout handling, automated testing and the distinction between software execution errors and actual verification failures.

## Anamaria Lazarescu - Member A

During the development of Mission Control, I used Claude as an AI assistant to support the design of the manifest structure, environment integration and manifest validation.

The main challenge was creating a common configuration interface for verification environments with different execution commands, output formats and test parameters, without modifying their original scripts.

An important lesson was that configuration files must be validated both syntactically and semantically. A JSON manifest may have a valid structure but still contain an incorrect command, an invalid regular expression, inconsistent seed configuration or missing timeout information. The project's fault-injection tests demonstrate the importance of detecting these problems before execution.

AI assistance was useful for exploring implementation alternatives, organizing validation rules and identifying potential edge cases. Nevertheless, its suggestions needed to be checked against the actual requirements and the behaviour of the verification environments.

Through this project, I developed a better understanding of configuration-driven software architecture, input validation, extensibility and the importance of clearly defined integration interfaces.

The main lesson is that AI can support technical development, but it does not replace independent verification, critical thinking or responsibility for the final implementation.
