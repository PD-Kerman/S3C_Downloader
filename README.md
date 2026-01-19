# S3impleClient | HuggingFace 下载加速器

🚀 **快速并行S3/HTTP下载器，专为模型文件优化**

S3impleClient 是一个简单、快速、稳健的异步下载器，专为大文件下载设计，特别是AI模型文件。多数模型镜像仓库采用S3，如Huggingface等。
S3impleClient 通过流水线并行传输，让下载变得轻松高效。

## ✨ 主要特性

- **流水线并行下载**：下载大块数据同时写入前一块，实现最大吞吐量。
- **S3 & HTTP 支持**：无缝兼容S3存储桶和HTTP服务器。
- **模型文件优化**：完美适配从HuggingFace、Civitai或其他S3镜像下载大型AI模型。
- **用户友好GUI**：桌面应用，提供进度跟踪、速度显示和取消功能。
- **HuggingFace 集成**：补丁HuggingFace Hub，实现加速下载。
- **高度可配置**：调整workers、块大小和目标路径。

## 🚀 快速开始
[Release发布页面](https://github.com/PD-Kerman/S3C_Downloader/releases/tag/0.1) 立刻下载！
输入HuggingFace下载链接，即可加速下载

示例: https://huggingface.co/unsloth/gpt-oss-20b-GGUF/resolve/main/gpt-oss-20b-Q4_1.gguf?download=true

- *tips*: 高级设置中workers提高可以加快下载速度

## 📸 截图
<img width="2648" height="1234" alt="2e8d9bad1ff5e9b667720e616c51f454" src="https://github.com/user-attachments/assets/4021f823-df01-4584-a505-a0cf46eb5220" />

<img width="1404" height="1160" alt="929485f74e242b40171e2571bc3122fc" src="https://github.com/user-attachments/assets/d52d6dae-a648-414c-9ef5-a65ad6d32114" />

<img width="1404" height="1160" alt="05c0f942012c0dd069396b6ea68d51b8" src="https://github.com/user-attachments/assets/31a876ca-1f82-4cb9-8fca-93c85c487199" />

## 🤝 贡献

欢迎贡献！详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 📄 许可证

Apache-2.0

## 🙏 致谢

感谢原项目作者 [KohakuBlueleaf (Shih-Ying Yeh)](https://github.com/KohakuBlueleaf) 
创建了优秀的 S3impleClient 项目
项目原地址：[https://github.com/KohakuBlueleaf/S3impleClient](https://github.com/KohakuBlueleaf/S3impleClient)。
