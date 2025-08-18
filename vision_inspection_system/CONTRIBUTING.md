# Contributing to Vision Inspection System

[English](#english) | [中文](#中文)

## English

Thank you for your interest in contributing to the Vision Inspection System! We welcome contributions from the community.

### How to Contribute

#### Reporting Bugs

Before creating bug reports, please check existing issues to avoid duplicates. When creating a bug report, include:

- A clear and descriptive title
- Steps to reproduce the issue
- Expected behavior
- Actual behavior
- System information (OS, Python version, etc.)
- Relevant logs or error messages

#### Suggesting Enhancements

Enhancement suggestions are tracked as GitHub issues. When creating an enhancement suggestion, include:

- A clear and descriptive title
- Detailed description of the proposed enhancement
- Use cases and benefits
- Possible implementation approach

#### Pull Requests

1. Fork the repository
2. Create a feature branch from `main`
   ```bash
   git checkout -b feature/your-feature-name
   ```
3. Make your changes
4. Add or update tests as needed
5. Update documentation
6. Ensure all tests pass
   ```bash
   python -m pytest tests/
   ```
7. Commit your changes
   ```bash
   git commit -m "feat: add amazing feature"
   ```
8. Push to your fork
   ```bash
   git push origin feature/your-feature-name
   ```
9. Create a Pull Request

### Commit Message Convention

We follow the [Conventional Commits](https://www.conventionalcommits.org/) specification:

- `feat:` New feature
- `fix:` Bug fix
- `docs:` Documentation changes
- `style:` Code style changes (formatting, etc.)
- `refactor:` Code refactoring
- `test:` Test additions or changes
- `chore:` Build process or auxiliary tool changes

### Code Style

- Follow PEP 8
- Use type hints where appropriate
- Maximum line length: 100 characters
- Use meaningful variable and function names
- Add docstrings to all functions and classes

### Testing

- Write unit tests for new features
- Ensure all tests pass before submitting PR
- Aim for >80% code coverage
- Include integration tests for complex features

---

## 中文

感谢您对视觉检测系统项目的贡献兴趣！我们欢迎社区的贡献。

### 如何贡献

#### 报告问题

在创建问题报告之前，请先检查现有问题以避免重复。创建问题报告时，请包含：

- 清晰描述性的标题
- 重现问题的步骤
- 预期行为
- 实际行为
- 系统信息（操作系统、Python版本等）
- 相关日志或错误信息

#### 功能建议

功能建议作为GitHub issues进行跟踪。创建功能建议时，请包含：

- 清晰描述性的标题
- 建议功能的详细描述
- 使用场景和好处
- 可能的实现方法

#### 拉取请求

1. Fork 仓库
2. 从 `main` 创建功能分支
   ```bash
   git checkout -b feature/你的功能名称
   ```
3. 进行修改
4. 根据需要添加或更新测试
5. 更新文档
6. 确保所有测试通过
   ```bash
   python -m pytest tests/
   ```
7. 提交更改
   ```bash
   git commit -m "feat: 添加精彩功能"
   ```
8. 推送到你的fork
   ```bash
   git push origin feature/你的功能名称
   ```
9. 创建拉取请求

### 提交信息规范

我们遵循[约定式提交](https://www.conventionalcommits.org/)规范：

- `feat:` 新功能
- `fix:` 错误修复
- `docs:` 文档更改
- `style:` 代码样式更改（格式化等）
- `refactor:` 代码重构
- `test:` 测试添加或更改
- `chore:` 构建过程或辅助工具更改

### 代码风格

- 遵循 PEP 8
- 适当使用类型提示
- 最大行长：100字符
- 使用有意义的变量和函数名
- 为所有函数和类添加文档字符串

### 测试

- 为新功能编写单元测试
- 提交PR前确保所有测试通过
- 目标代码覆盖率 >80%
- 为复杂功能包含集成测试

---

## Code of Conduct

Please note that this project is released with a [Code of Conduct](CODE_OF_CONDUCT.md). By participating in this project you agree to abide by its terms.

## Questions?

Feel free to open an issue with your question or contact the maintainers directly.

Thank you for contributing! 🎉