# 📦 GitHub 部署指南

## 快速部署（推荐）

### 方法1：使用自动部署脚本

```bash
# 添加执行权限
chmod +x deploy_to_github.sh

# 运行部署脚本
./deploy_to_github.sh
```

脚本会自动：
1. 创建GitHub仓库
2. 初始化Git
3. 提交所有文件
4. 推送到GitHub
5. 配置GitHub Pages

---

## 手动部署步骤

### 步骤1：创建GitHub仓库

1. 访问 [GitHub New Repository](https://github.com/new)
2. 填写信息：
   - **Repository name**: `vision-inspection-system`
   - **Description**: `Industrial Vision Inspection System - AI-powered quality control`
   - **Public/Private**: 选择 Public
   - ⚠️ **不要**勾选 "Initialize this repository with a README"
3. 点击 **Create repository**

### 步骤2：本地Git配置

在项目目录执行：

```bash
# 初始化Git仓库
git init

# 配置用户信息（替换为您的信息）
git config user.name "your-username"
git config user.email "your-email@example.com"

# 添加所有文件
git add -A

# 创建初始提交
git commit -m "🚀 Initial commit: Industrial Vision Inspection System"

# 设置主分支
git branch -M main
```

### 步骤3：推送到GitHub

```bash
# 添加远程仓库（替换YOUR_USERNAME）
git remote add origin https://github.com/YOUR_USERNAME/vision-inspection-system.git

# 推送代码
git push -u origin main
```

如果提示输入密码：
- **没有2FA**：使用GitHub密码
- **启用2FA**：使用Personal Access Token
  - 创建Token: https://github.com/settings/tokens/new
  - 权限：勾选 `repo`

### 步骤4：配置GitHub Pages

1. 访问仓库Settings: `https://github.com/YOUR_USERNAME/vision-inspection-system/settings`
2. 左侧菜单找到 **Pages**
3. 配置：
   - **Source**: Deploy from a branch
   - **Branch**: main
   - **Folder**: /docs
4. 点击 **Save**
5. 等待几分钟后访问: `https://YOUR_USERNAME.github.io/vision-inspection-system/`

### 步骤5：完善仓库信息

1. **添加描述和网站**
   - 在仓库主页点击齿轮图标
   - **Description**: `🏭 Industrial Vision Inspection System with AI-powered defect detection`
   - **Website**: `https://YOUR_USERNAME.github.io/vision-inspection-system/`

2. **添加Topics**
   点击齿轮图标旁的Topics，添加：
   - `computer-vision`
   - `industrial-automation`
   - `quality-control`
   - `ai`
   - `python`
   - `modbus`
   - `plc`
   - `real-time`

3. **选择License**
   - 已包含MIT License

---

## 更新代码

### 日常更新

```bash
# 查看状态
git status

# 添加修改
git add .

# 提交
git commit -m "feat: 添加新功能"

# 推送
git push
```

### 提交信息规范

使用约定式提交：

- `feat:` 新功能
- `fix:` 修复bug
- `docs:` 文档更新
- `style:` 代码格式
- `refactor:` 重构
- `test:` 测试
- `chore:` 构建/工具

示例：
```bash
git commit -m "feat: 添加相机自动对焦功能"
git commit -m "fix: 修复Modbus连接超时问题"
git commit -m "docs: 更新API文档"
```

---

## 常见问题

### 1. 推送失败：认证错误

**问题**：`remote: Support for password authentication was removed`

**解决**：使用Personal Access Token
1. 访问: https://github.com/settings/tokens/new
2. 生成token（勾选repo权限）
3. 使用token代替密码

### 2. 推送失败：仓库不存在

**问题**：`remote: Repository not found`

**解决**：
```bash
# 检查远程地址
git remote -v

# 更正地址
git remote set-url origin https://github.com/YOUR_USERNAME/vision-inspection-system.git
```

### 3. GitHub Pages不显示

**问题**：访问Pages地址显示404

**解决**：
1. 确认Settings > Pages已配置
2. 等待5-10分钟生效
3. 检查docs/index.html文件存在
4. 清除浏览器缓存

### 4. 大文件无法推送

**问题**：`this exceeds GitHub's file size limit`

**解决**：
```bash
# 使用Git LFS
git lfs track "*.pth"
git lfs track "*.h5"
git add .gitattributes
git commit -m "Add Git LFS"
```

---

## 项目状态徽章

在README.md顶部添加徽章：

```markdown
![GitHub stars](https://img.shields.io/github/stars/YOUR_USERNAME/vision-inspection-system)
![GitHub forks](https://img.shields.io/github/forks/YOUR_USERNAME/vision-inspection-system)
![GitHub issues](https://img.shields.io/github/issues/YOUR_USERNAME/vision-inspection-system)
![GitHub license](https://img.shields.io/github/license/YOUR_USERNAME/vision-inspection-system)
```

---

## 自动化CI/CD

创建 `.github/workflows/ci.yml`：

```yaml
name: CI

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: '3.8'
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        
    - name: Run tests
      run: |
        python -m pytest tests/
```

---

## 完成检查清单

- [ ] GitHub仓库已创建
- [ ] 代码已推送
- [ ] README显示正常
- [ ] GitHub Pages已启用
- [ ] 项目主页可访问
- [ ] Topics已添加
- [ ] Description已设置
- [ ] License已选择
- [ ] 第一个Star ⭐

---

## 获取帮助

- 📧 Email: vision-system@example.com
- 💬 Issues: https://github.com/YOUR_USERNAME/vision-inspection-system/issues
- 📖 Wiki: https://github.com/YOUR_USERNAME/vision-inspection-system/wiki

---

**祝贺！您的项目已成功部署到GitHub！** 🎉