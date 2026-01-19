# S3impleClient | HuggingFace/S3 下载加速器
🚀 **快速并行S3/HTTP下载器，专为模型文件下载优化**
S3impleClient 是一个简单、快速、稳健的异步下载器，专为大文件下载设计，特别是AI模型文件。多数模型镜像仓库采用S3，S3impleClient 通过流水线并行传输，让下载变得轻松高效。
## ✨ 主要特性
- **流水线并行下载**：下载大块数据同时写入前一块，实现最大吞吐量。
- **S3 & HTTP 支持**：无缝兼容S3存储桶和HTTP服务器。
- **模型文件优化**：完美适配从HuggingFace、Civitai或其他S3镜像下载大型AI模型。
- **用户友好GUI**：桌面应用，提供进度跟踪、速度显示和取消功能。
- **HuggingFace 集成**：补丁HuggingFace Hub，实现加速下载。
- **高度可配置**：调整workers、块大小和目标路径。
## 🚀 快速开始

前往[Release](https://github.com/PD-Kerman/S3C_Downloader/releases/tag/0.1) 下载并开始！

📸 截图
<img width="1404" height="1160" alt="929485f74e242b40171e2571bc3122fc" src="https://github.com/user-attachments/assets/e3ab9af1-39e6-466e-aa1d-9101b8d0c01d" />
<img width="1404" height="1160" alt="05c0f942012c0dd069396b6ea68d51b8" src="https://github.com/user-attachments/assets/7ead16da-2e63-4100-a0e4-7ce16fd83cf3" />



## 🤝 贡献
欢迎贡献！详见 CONTRIBUTING.md (CONTRIBUTING.md)。

## 📄 许可证
Apache-2.0

## 🙏 致谢
- 感谢原项目作者 KohakuBlueleaf (Shih-Ying Yeh) (https://github.com/KohakuBlueleaf) 
- 创建了优秀的 S3impleClient 项目。
- 项目原地址：https://github.com/KohakuBlueleaf/S3impleClient (https://github.com/KohakuBlueleaf/S3impleClient)。
