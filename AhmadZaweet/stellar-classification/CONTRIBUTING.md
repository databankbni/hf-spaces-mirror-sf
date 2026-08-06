# Contributing to Stellar Classification

First off, thank you for considering contributing to this project! It's people like you that make the open-source community such an amazing place to learn, inspire, and create.

## How Can I Contribute?

### Reporting Bugs
* Check the existing issues to see if the bug has already been reported.
* Open a new issue with a clear title and a detailed description of the problem.
* Include steps to reproduce the bug and any relevant logs or screenshots.

### Suggesting Enhancements
* Open an issue to discuss your proposed changes.
* Provide a clear rationale for the enhancement and how it benefits the project.

### Pull Requests
1. Fork the repository.
2. Create a new branch for your feature or bugfix: `git checkout -b feature-name`.
3. Make your changes and ensure they follow the project's coding standards.
4. Run tests using `pytest` to ensure no regressions were introduced.
5. Commit your changes: `git commit -m 'Add some feature'`.
6. Push to the branch: `git push origin feature-name`.
7. Submit a pull request to the `main` branch.

## Coding Standards
* We use **pre-commit hooks** to automate linting and formatting. Please install them by running:
  ```bash
  pre-commit install
  ```
  This will ensure that `ruff` (linter and formatter) runs automatically before every commit.
* Write unit tests for new functionality in the `tests/` directory.
* Ensure all existing tests pass by running `pytest tests/`.

## License
By contributing, you agree that your contributions will be licensed under the project's [GPL 3.0 License](LICENSE).
