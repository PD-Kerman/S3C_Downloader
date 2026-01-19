"""
S3impleClient 下载器的图形用户界面应用程序。

此模块为使用 S3impleClient 下载文件提供图形用户界面。
支持 URL 输入、高级配置（workers、chunk size、destination）、
实时进度跟踪（速度、ETA）、下载取消和自动清理。

主要功能：
- 使用 CustomTkinter 的用户友好界面
- 可配置的下载参数
- 带有速度和 ETA 的实时进度更新
- 支持取消并正确清理
- 错误处理和日志记录

使用方法：
    运行 GUI 应用程序从 URL 下载文件。
    配置高级选项以优化性能。
"""

# External imports: Core libraries for async, threading, time, and file handling
import asyncio
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

# GUI library: CustomTkinter for modern UI components
import customtkinter as ctk

# S3impleClient imports: Core download functionality and configurations
import s3impleclient as s3c
from s3impleclient.download import Downloader, DownloadConfig
from s3impleclient.progress import CallbackProgressTracker


class S3CDownloaderApp(ctk.CTk):
    """
    S3impleClient 下载器主 GUI 应用程序类。

    功能：
    - 下载的 URL 输入
    - workers、chunk size 和 destination 的高级选项配置
    - 实时进度、速度和 ETA 显示
    - 下载取消支持
    - 错误时自动文件清理
    """

    # 类常量：默认值和 UI 设置，用于保持一致性和可维护性
    # 这些常量在整个类中使用，避免魔法数字并确保一致性
    DEFAULT_WORKERS = 8       # 默认并行下载 workers 数量
    DEFAULT_CHUNK_MB = 10     # 默认块大小（MB）
    DEFAULT_DEST = "./"       # 默认下载目标目录
    WINDOW_WIDTH = 700        # 主窗口宽度（像素）
    WINDOW_HEIGHT = 550       # 主窗口高度（像素）
    PROGRESS_BAR_WIDTH = 350  # 进度条宽度（像素）


    def __init__(self):
        """
        初始化 GUI 应用程序。

        设置窗口，构建所有 UI 组件，并准备用户交互。
        """
        super().__init__()
        self._setup_window()
        self._build_ui()

    def _setup_window(self):
        """配置主窗口属性：标题和大小。"""
        self.title("S3impleClient Downloader")
        self.geometry(f"{self.WINDOW_WIDTH}x{self.WINDOW_HEIGHT}")

    def _build_ui(self):
        """按逻辑顺序构建所有 UI 组件。"""
        self._build_url_input()
        self._build_buttons()
        self._build_advanced_options()
        self._build_progress()
        self._build_status()

    def _build_url_input(self):
        """构建 URL 输入部分，包括标签和输入字段。"""
        self.url_label = ctk.CTkLabel(self, text="Download URL:")
        self.url_label.pack(pady=(10, 0), padx=10, anchor="w")
        self.url_entry = ctk.CTkEntry(self, placeholder_text="https://example.com/file.bin")
        self.url_entry.pack(pady=(0, 10), padx=10, fill="x")

    def _build_buttons(self):
        """在水平框架中构建下载和取消按钮。"""
        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack(pady=5)
        self.download_btn = ctk.CTkButton(button_frame, text="Download", command=self.start_download)
        self.download_btn.pack(side="left", padx=5)
        self.cancel_btn = ctk.CTkButton(button_frame, text="Cancel", command=self.cancel_download, state="disabled")
        self.cancel_btn.pack(side="left", padx=5)

    def _build_advanced_options(self):
        """构建高级选项部分，用于 workers、chunk size 和 destination。"""
        self.advanced_frame = ctk.CTkFrame(self)
        self.advanced_frame.pack(pady=5, padx=10, fill="x")
        ctk.CTkLabel(self.advanced_frame, text="Advanced Options").pack(pady=(10, 5), padx=10, anchor="w")
        self.advanced_content = ctk.CTkFrame(self.advanced_frame)
        self.advanced_content.pack(pady=5, padx=10, fill="x")

        # Workers input
        ctk.CTkLabel(self.advanced_content, text="Workers:")  # 保持英文，因为是参数名.grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.workers_entry = ctk.CTkEntry(self.advanced_content, placeholder_text=str(self.DEFAULT_WORKERS), width=100)
        self.workers_entry.grid(row=0, column=1, padx=5, pady=5, sticky="w")

        # Chunk size input
        ctk.CTkLabel(self.advanced_content, text="Chunk Size (MB):").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.chunk_entry = ctk.CTkEntry(self.advanced_content, placeholder_text=str(self.DEFAULT_CHUNK_MB), width=100)
        self.chunk_entry.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        # Destination input
        ctk.CTkLabel(self.advanced_content, text="Destination:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.dest_entry = ctk.CTkEntry(self.advanced_content, placeholder_text=self.DEFAULT_DEST, width=300)
        self.dest_entry.grid(row=2, column=1, padx=5, pady=5, sticky="ew")

    def _build_progress(self):
        """构建进度条和相关的速度/ETA 标签。"""
        progress_frame = ctk.CTkFrame(self, fg_color="transparent")
        progress_frame.pack(pady=10)
        self.progress_bar = ctk.CTkProgressBar(progress_frame, width=self.PROGRESS_BAR_WIDTH)
        self.progress_bar.pack(side="left")
        self.speed_label = ctk.CTkLabel(progress_frame, text="Speed: 0 MB/s", font=("Arial", 12))
        self.speed_label.pack(side="left", padx=(10, 0))
        self.eta_label = ctk.CTkLabel(progress_frame, text="ETA: --", font=("Arial", 12))
        self.eta_label.pack(side="left", padx=(10, 0))

    def _build_status(self):
        """构建状态文本区域，用于日志和消息。"""
        self.status_text = ctk.CTkTextbox(self, wrap="word")
        self.status_text.pack(pady=10, padx=10, fill="both", expand=True)
        self.status_text.insert("0.0", "Ready to download...\n")



    def start_download(self):
        """
        当下载按钮点击时启动下载过程。

        验证输入，设置 UI 状态，解析选项，并启动下载线程。
        """
        url = self.url_entry.get().strip()
        if not url:
            self.status_text.insert("end", "Please enter a URL.\n")
            return

        # Parse and validate options
        options = self._parse_options()
        if options is None:
            return

        workers, chunk_mb, dest_input = options

        # Prepare UI and state
        self._prepare_download_ui(url, workers)

        # Determine destination path
        dest_path = self._get_dest_path(url, dest_input)
        self.current_dest = dest_path

        # Start download in background thread
        thread = threading.Thread(target=self.download_thread, args=(url, workers, chunk_mb, dest_path))
        thread.start()

    def _parse_options(self):
        """
        从 UI 输入解析和验证高级选项。

        返回：
            tuple: 如果有效，则 (workers, chunk_mb, dest_input)，否则 None。
        """
        try:
            workers_input = self.workers_entry.get().strip()
            workers = int(workers_input) if workers_input else self.DEFAULT_WORKERS
            chunk_mb = int(self.chunk_entry.get() or self.DEFAULT_CHUNK_MB)
            dest_input = self.dest_entry.get() or self.DEFAULT_DEST
            return workers, chunk_mb, dest_input
        except ValueError:
            self.status_text.insert("end", "Invalid advanced options.\n")
            self.download_btn.configure(state="normal", text="Download")
            return None

    def _prepare_download_ui(self, url, workers):
        """
        为下载开始准备 UI 元素。

        参数：
            url (str): 下载 URL。
            workers (int): 配置的 workers 数量。
        """
        self.cancel_event = threading.Event()
        self.cancel_event.clear()
        self.download_btn.configure(state="disabled", text="Downloading...")
        self.cancel_btn.configure(state="normal")
        self.speed_label.configure(text="Speed: 0 MB/s")
        self.eta_label.configure(text="ETA: --")
        self.status_text.insert("end", f"Starting download: {url}\n")
        self.status_text.insert("end", f"Workers set to: {workers}\n")
        self.start_time = time.time()  # Record start time for speed/ETA calculation

    def _get_dest_path(self, url: str, dest_input: str) -> Path:
        """
        确定下载的完整目标路径。

        如果 dest_input 是目录，则从 URL 提取文件名并附加。
        否则，直接将 dest_input 用作文件路径。

        参数：
            url (str): 下载 URL，如需提取文件名。
            dest_input (str): 用户提供的目标（目录或文件路径）。

        返回：
            Path: 解析的目标文件路径。
        """
        dest = Path(dest_input)
        if dest.is_dir():
            # Extract filename from URL path
            parsed = urlparse(url)
            filename = unquote(parsed.path.split("/")[-1]) or "download"
            return dest / filename
        else:
            return dest

    def _format_eta(self, seconds):
        """
        将秒数格式化为人类可读的 ETA 字符串。

        参数：
            seconds (float): 秒数。

        返回：
            str: 格式化的字符串，如 "2m 30s" 或 "1h 15m"。
        """
        if seconds < 60:
            return f"{int(seconds)}s"
        elif seconds < 3600:
            return f"{int(seconds // 60)}m {int(seconds % 60)}s"
        else:
            return f"{int(seconds // 3600)}h {int((seconds % 3600) // 60)}m"

    def cancel_download(self):
        """
        当取消按钮点击时取消正在进行的下载。

        设置取消事件并记录操作。UI 重置在异常捕获时发生。
        """
        self.cancel_event.set()
        self.status_text.insert("end", "Cancelling download...\n")

    def download_thread(self, url, workers, chunk_mb, dest_path):
        """
        在后台线程中执行下载，以避免阻塞 UI。

        参数：
            url (str): 下载 URL。
            workers (int): 并行 workers 数量。
            chunk_mb (int): 块大小（MB）。
            dest_path (Path): 目标文件路径。
        """
        # 定义带有取消检查的进度回调
        def progress_callback(current, total):
            if self.cancel_event.is_set():
                raise Exception("Download cancelled")
            self.after(0, self._update_progress, current, total)

        # 设置下载器配置
        tracker = CallbackProgressTracker(progress_callback)
        config = DownloadConfig(
            max_workers=workers,
            chunk_size=chunk_mb * 1024 * 1024
        )
        downloader = Downloader(config)

        # 运行异步下载并处理结果
        try:
            result = asyncio.run(downloader.download_to_file_async(url, dest_path, progress_tracker=tracker))
            self.after(0, self._on_download_complete, result)
        except Exception as e:
            error_msg = "Download cancelled" if "cancelled" in str(e).lower() else str(e)
            self.after(0, self._on_download_error, error_msg)

    def _update_progress(self, current, total):
        """
        根据下载进度更新进度 UI 元素。

        参数：
            current (int): 已下载字节数。
            total (int): 总字节数。
        """
        if total > 0:
            progress = current / total
            self.progress_bar.set(progress)
        self.status_text.insert("end", f"Progress: {current}/{total} bytes\n")
        self.status_text.see("end")

        # 计算并更新速度和 ETA
        self._update_speed_and_eta(current, total)

    def _update_speed_and_eta(self, current, total):
        """
        计算并显示下载速度和预计到达时间。

        参数：
            current (int): 已下载字节。
            total (int): 总字节。
        """
        elapsed = time.time() - self.start_time
        if elapsed > 0 and current > 0:
            speed_bps = current / elapsed
            speed_mbs = speed_bps / (1024 * 1024)
            self.speed_label.configure(text=f"Speed: {speed_mbs:.1f} MB/s")

            remaining = total - current
            if speed_bps > 0 and remaining > 0:
                eta_seconds = remaining / speed_bps
                eta_str = self._format_eta(eta_seconds)
                self.eta_label.configure(text=f"ETA: {eta_str}")
            else:
                self.eta_label.configure(text="ETA: --")
        else:
            self.speed_label.configure(text="Speed: 0 MB/s")
            self.eta_label.configure(text="ETA: --")

    def _on_download_complete(self, result):
        """
        处理成功的下载完成。

        参数：
            result: 来自 S3impleClient 的 DownloadResult。
        """
        if result.success:
            self.status_text.insert("end", f"Download complete: {result.path} ({result.total_bytes} bytes)\n")
        else:
            self.status_text.insert("end", f"Download failed: {result.error}\n")
        self._reset_ui_after_download()

    def _on_download_error(self, error):
        """
        处理下载错误或取消。

        参数：
            error (str): 错误消息。
        """
        self.status_text.insert("end", f"Error: {error}\n")
        self._cleanup_partial_file()
        self._reset_ui_after_download()

    def _cleanup_partial_file(self):
        """尝试删除部分下载文件（如果存在）。"""
        dest_path = getattr(self, 'current_dest', None)
        if dest_path and dest_path.exists():
            try:
                dest_path.unlink()
                self.status_text.insert("end", f"Cleaned up partial file: {dest_path}\n")
            except OSError as e:
                self.status_text.insert("end", f"Could not clean up partial file: {e}\n")

    def _reset_ui_after_download(self):
        """在下载完成或错误后将 UI 元素重置为就绪状态。"""
        self.speed_label.configure(text="Speed: 0 MB/s")
        self.eta_label.configure(text="ETA: --")
        self.download_btn.configure(state="normal", text="Download")
        self.cancel_btn.configure(state="disabled")


def main():
    """
    GUI 应用程序的入口点。

    设置 CustomTkinter 外观并启动主事件循环。
    """
    ctk.set_appearance_mode("system")  # Follow system dark/light mode
    ctk.set_default_color_theme("blue")  # Use blue color theme
    app = S3CDownloaderApp()
    app.mainloop()


if __name__ == "__main__":
    main()