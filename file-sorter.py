import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os
import shutil
from PIL import Image, ImageTk
import threading
import time
import subprocess
import platform
import traceback
import logging
import json
import hashlib

# Try to import OpenCV for video support (optional)
try:
    import cv2
    CV2_SUPPORT = True
    print("✅ OpenCV imported successfully")
except ImportError as e:
    CV2_SUPPORT = False
    cv2 = None
    print(f"❌ OpenCV import failed: {e}")

# Try to import pygame for audio (optional)
try:
    import pygame
    PYGAME_SUPPORT = True
    print("✅ Pygame imported successfully")
except ImportError as e:
    PYGAME_SUPPORT = False
    print(f"❌ Pygame import failed: {e}")

# Try to import HEIC support
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC_SUPPORT = True
except ImportError:
    try:
        import pyheif
        HEIC_SUPPORT = True
    except ImportError:
        HEIC_SUPPORT = False

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MediaSwiper:
    def __init__(self, root):
        self.root = root
        self.root.title("Media Swiper Pro")
        self.root.geometry("1200x800")  # More reasonable window size
        self.root.configure(bg='#0d1117')
        
        # Config file path
        self.config_file = os.path.expanduser("~/.media_swiper_config.json")
        
        # Initialize capabilities
        self.cv2_support = CV2_SUPPORT
        self.audio_support = False
        self.pygame_status = "❌ Not available"
        
        self._init_audio_support()
        
        # App state
        self.source_folder = ""
        self.output_folder = ""
        self.media_files = []
        self.current_file = None
        self.current_index = 0
        self.skip_count = 0
        self.processed_count = 0
        
        # Recent actions tracking
        self.recent_actions = []
        self.recent_file_moves = []
        
        # Duplicate detection
        self.file_hashes = {}
        self.duplicates_found = []
        self.auto_skip_files = []
        
        # File type support
        self.supported_extensions = {
            'images': ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp', '.heic', '.heif', 
                      '.ico', '.svg', '.tga', '.dds', '.exr', '.hdr', '.psd', '.xcf', '.raw', 
                      '.cr2', '.nef', '.arw', '.dng', '.orf', '.rw2'],
            'videos': ['.mp4', '.mov', '.avi', '.mkv', '.m4v', '.3gp', '.webm', '.flv', '.wmv', 
                      '.mpg', '.mpeg', '.m2v', '.ts', '.mts', '.vob', '.ogv', '.rm', '.rmvb',
                      '.asf', '.divx', '.xvid', '.f4v', '.m4p', '.qt'],
            'audio': ['.mp3', '.wav', '.aac', '.m4a', '.ogg', '.flac', '.wma', '.aiff', '.au',
                     '.ra', '.amr', '.opus', '.ac3', '.dts', '.ape', '.mka', '.oga', '.spx'],
            'documents': ['.pdf', '.doc', '.docx', '.txt', '.rtf', '.odt', '.pages', '.tex',
                         '.md', '.html', '.htm', '.xml', '.csv', '.xls', '.xlsx', '.ppt', 
                         '.pptx', '.odp', '.key', '.numbers'],
            'archives': ['.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz', '.dmg', '.pkg',
                        '.deb', '.rpm', '.msi', '.exe', '.app', '.iso', '.img'],
            'other': ['.json', '.yml', '.yaml', '.ini', '.cfg', '.log', '.db', '.sql', '.py',
                     '.js', '.css', '.php', '.java', '.cpp', '.c', '.h', '.swift', '.go']
        }
        
        self.setup_styles()
        self.create_widgets()

    def _init_audio_support(self):
        """Initialize audio support with error handling"""
        if not PYGAME_SUPPORT:
            logger.info("❌ Pygame not available - audio support disabled")
            return
            
        try:
            pygame_version = pygame.version.ver
            print(f"🎮 Pygame version: {pygame_version}")
            
            # Try standard initialization
            pygame.mixer.quit()
            pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=1024)
            pygame.mixer.init()
            
            if pygame.mixer.get_init():
                self.audio_support = True
                self.pygame_status = "✅ Available"
                logger.info("✅ Pygame audio initialized successfully")
                print("✅ Audio support enabled")
            else:
                # Try minimal initialization
                pygame.mixer.quit()
                pygame.mixer.init()
                if pygame.mixer.get_init():
                    self.audio_support = True
                    self.pygame_status = "✅ Available (basic)"
                    logger.info("✅ Pygame audio initialized (minimal)")
                else:
                    raise Exception("Mixer initialization failed")
                    
        except Exception as e:
            self.audio_support = False
            self.pygame_status = f"❌ Init failed: {str(e)[:50]}..."
            logger.warning(f"❌ Pygame error: {str(e)}")

    def setup_styles(self):
        """Setup modern dark styling"""
        try:
            style = ttk.Style()
            style.theme_use('clam')
            
            style.configure('Modern.TButton',
                           background='#21262d', foreground='#f0f6fc',
                           borderwidth=1, focuscolor='none',
                           font=('Arial', 12, 'bold'), relief='flat')
            
            style.map('Modern.TButton',
                     background=[('active', '#30363d'), ('pressed', '#161b22')])
            
            style.configure('Accept.TButton',
                           background='#238636', foreground='white',
                           font=('Arial', 14, 'bold'))
            
            style.map('Accept.TButton', background=[('active', '#2ea043')])
            
            style.configure('Reject.TButton',
                           background='#da3633', foreground='white',
                           font=('Arial', 14, 'bold'))
            
            style.map('Reject.TButton', background=[('active', '#f85149')])
            
        except Exception as e:
            logger.error(f"Style setup failed: {e}")

    def create_widgets(self):
        """Create the main UI"""
        try:
            # Main container
            main_container = tk.Frame(self.root, bg='#0d1117')
            main_container.pack(fill=tk.BOTH, expand=True, padx=25, pady=25)
            
            # Content layout
            content_frame = tk.Frame(main_container, bg='#0d1117')
            content_frame.pack(fill=tk.BOTH, expand=True)
            
            # Sidebar
            self.sidebar = tk.Frame(content_frame, bg='#161b22', width=180)
            self.sidebar.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 20))
            self.sidebar.pack_propagate(False)
            
            # Main content
            main_frame = tk.Frame(content_frame, bg='#0d1117')
            main_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
            
            self._create_header(main_frame)
            self._create_setup_frame(main_frame)
            self._create_swiper_frame(main_frame)
            self._create_sidebar()
            
            # Load settings and bind keys
            self.load_previous_settings()
            self._bind_keyboard_shortcuts()
            
        except Exception as e:
            logger.error(f"Widget creation failed: {e}")
            traceback.print_exc()

    def _create_header(self, parent):
        """Create app header"""
        tk.Label(parent, text="📱 Media Swiper Pro", 
                bg='#0d1117', fg='#f0f6fc',
                font=('Arial', 32, 'bold')).pack(pady=(0, 10))
        
        tk.Label(parent, text="Tinder-style media organization",
                bg='#0d1117', fg='#8b949e',
                font=('Arial', 16)).pack(pady=(0, 40))

    def _create_setup_frame(self, parent):
        """Create setup interface"""
        self.setup_frame = tk.Frame(parent, bg='#161b22', relief=tk.FLAT, bd=2)
        self.setup_frame.pack(fill=tk.X, pady=(0, 20))
        
        tk.Label(self.setup_frame, text="🚀 Quick Setup",
                bg='#161b22', fg='#f0f6fc',
                font=('Arial', 20, 'bold')).pack(pady=20)
        
        # Folder selection buttons
        folder_frame = tk.Frame(self.setup_frame, bg='#161b22')
        folder_frame.pack(pady=15)
        
        ttk.Button(folder_frame, text="📂 Select Source Folder",
                  command=self.select_source_folder,
                  style='Modern.TButton').pack(pady=10)
        
        ttk.Button(folder_frame, text="📁 Select Output Folder",
                  command=self.select_output_folder,
                  style='Modern.TButton').pack(pady=10)
        
        # Status labels
        self.status_frame = tk.Frame(self.setup_frame, bg='#161b22')
        self.status_frame.pack(pady=20, fill=tk.X, padx=30)
        
        self.source_label = tk.Label(self.status_frame,
                                   text="📂 Source: No folder selected",
                                   bg='#161b22', fg='#8b949e',
                                   font=('Arial', 12), anchor='w')
        self.source_label.pack(fill=tk.X, pady=2)
        
        self.output_label = tk.Label(self.status_frame,
                                   text="📁 Output: No folder selected",
                                   bg='#161b22', fg='#8b949e',
                                   font=('Arial', 12), anchor='w')
        self.output_label.pack(fill=tk.X, pady=2)
        
        # Feature status
        info_label = tk.Label(self.status_frame,
                            text=self._get_feature_status_text(),
                            bg='#0d1421', fg='#58a6ff',
                            font=('Arial', 11), justify=tk.LEFT,
                            relief=tk.FLAT, bd=1, padx=15, pady=10)
        info_label.pack(fill=tk.X, pady=(15, 0))
        
        # Start button
        self.start_button = ttk.Button(self.setup_frame,
                                     text="🎯 Start Swiping!",
                                     command=self.start_swiping,
                                     style='Accept.TButton',
                                     state='disabled')
        self.start_button.pack(pady=20)

    def _create_swiper_frame(self, parent):
        """Create swiping interface"""
        self.swiper_frame = tk.Frame(parent, bg='#0d1117')
        
        # Media display area (PRACTICAL SIZE - ensures buttons are visible)
        self.media_container = tk.Frame(self.swiper_frame, 
                                      bg='#000000', relief=tk.RAISED, bd=2,
                                      width=700, height=400)  # Much more reasonable size
        self.media_container.pack(pady=8)
        self.media_container.pack_propagate(False)
        
        # File info
        self.file_info = tk.Label(self.swiper_frame, text="",
                                bg='#0d1117', fg='#8b949e',
                                font=('Arial', 11))
        self.file_info.pack(pady=3)
        
        # Progress info
        self.progress_info = tk.Label(self.swiper_frame, text="",
                                    bg='#0d1117', fg='#f0f6fc',
                                    font=('Arial', 13, 'bold'))
        self.progress_info.pack(pady=2)
        
        # Stats info
        self.stats_info = tk.Label(self.swiper_frame, text="",
                                 bg='#0d1117', fg='#8b949e',
                                 font=('Arial', 9))
        self.stats_info.pack(pady=2)
        
        self._create_action_buttons()
        self._create_control_buttons()

    def _create_action_buttons(self):
        """Create main action buttons"""
        action_frame = tk.Frame(self.swiper_frame, bg='#0d1117')
        action_frame.pack(pady=12)
        
        self.back_button = ttk.Button(action_frame, text="⬅️ BACK",
                                    command=self.go_back,
                                    style='Modern.TButton', state='disabled')
        self.back_button.pack(side=tk.LEFT, padx=8)
        
        ttk.Button(action_frame, text="❌ DON'T WANT",
                  command=self.reject_file,
                  style='Reject.TButton').pack(side=tk.LEFT, padx=8)
        
        ttk.Button(action_frame, text="⏭️ SKIP",
                  command=self.skip_file,
                  style='Modern.TButton').pack(side=tk.LEFT, padx=8)
        
        ttk.Button(action_frame, text="✅ WANT",
                  command=self.accept_file,
                  style='Accept.TButton').pack(side=tk.LEFT, padx=8)

    def _create_control_buttons(self):
        """Create control buttons"""
        control_frame = tk.Frame(self.swiper_frame, bg='#0d1117')
        control_frame.pack(pady=8)
        
        ttk.Button(control_frame, text="👁️ Preview",
                  command=self.system_preview,
                  style='Modern.TButton').pack(side=tk.LEFT, padx=6)
        
        ttk.Button(control_frame, text="🔄 Reload",
                  command=self.reload_current,
                  style='Modern.TButton').pack(side=tk.LEFT, padx=6)
        
        ttk.Button(control_frame, text="📊 Stats",
                  command=self.show_stats,
                  style='Modern.TButton').pack(side=tk.LEFT, padx=6)
        
        ttk.Button(control_frame, text="⚙️ Setup",
                  command=self.back_to_setup,
                  style='Modern.TButton').pack(side=tk.LEFT, padx=6)

    def _create_sidebar(self):
        """Create sidebar with queue and recent actions"""
        # Queue section
        tk.Label(self.sidebar, text="📋 Queue",
                bg='#161b22', fg='#f0f6fc',
                font=('Arial', 14, 'bold')).pack(pady=(10, 5))
        
        self.queue_position = tk.Label(self.sidebar, text="",
                                     bg='#161b22', fg='#8b949e',
                                     font=('Arial', 10))
        self.queue_position.pack(pady=(0, 10))
        
        # Queue canvas
        queue_canvas = tk.Canvas(self.sidebar, bg='#161b22', highlightthickness=0,
                               width=160, height=200)
        queue_canvas.pack(fill=tk.BOTH, expand=True, padx=5)
        
        self.queue_inner_frame = tk.Frame(queue_canvas, bg='#161b22')
        queue_canvas.create_window((0, 0), window=self.queue_inner_frame, anchor="nw")
        
        def configure_scroll_region(event):
            queue_canvas.configure(scrollregion=queue_canvas.bbox("all"))
        
        self.queue_inner_frame.bind("<Configure>", configure_scroll_region)
        self.queue_canvas = queue_canvas
        
        # Recent actions section
        tk.Label(self.sidebar, text="📝 Recent Actions",
                bg='#161b22', fg='#f0f6fc',
                font=('Arial', 12, 'bold')).pack(pady=(20, 5))
        
        recent_canvas = tk.Canvas(self.sidebar, bg='#161b22', highlightthickness=0,
                                width=160, height=150)
        recent_canvas.pack(fill=tk.X, padx=5)
        
        self.recent_frame = tk.Frame(recent_canvas, bg='#161b22')
        recent_canvas.create_window((0, 0), window=self.recent_frame, anchor="nw")
        
        def configure_recent_scroll(event):
            recent_canvas.configure(scrollregion=recent_canvas.bbox("all"))
        
        self.recent_frame.bind("<Configure>", configure_recent_scroll)
        self.recent_canvas = recent_canvas

    def _bind_keyboard_shortcuts(self):
        """Bind keyboard shortcuts"""
        self.root.bind('<Left>', lambda e: self.safe_action(self.reject_file))
        self.root.bind('<Right>', lambda e: self.safe_action(self.accept_file))
        self.root.bind('<space>', lambda e: self.safe_action(self.skip_file))
        self.root.bind('<BackSpace>', lambda e: self.safe_action(self.go_back))
        self.root.focus_set()

    def _get_feature_status_text(self):
        """Generate feature status text"""
        cv2_available = self.cv2_support and cv2 is not None
        
        return f"""✨ Available Features:
📸 Image Support: ✅ Full support
🎬 Video Support: {'✅ Native playback' if cv2_available else '❌ Install opencv-python'}
🔊 Audio Support: {self.pygame_status}
📱 HEIC Support: {'✅ Available' if HEIC_SUPPORT else '❌ Install pillow-heif'}"""

    def safe_action(self, action):
        """Safely execute any action with error handling"""
        try:
            action()
        except Exception as e:
            logger.error(f"Error in action {action.__name__}: {str(e)}")
            messagebox.showerror("Error", f"Action failed: {str(e)}")

    # CONFIG & FOLDER MANAGEMENT
    def select_source_folder(self):
        """Select source folder containing media"""
        try:
            initial_dir = self._load_previous_folder('source')
            
            folder = filedialog.askdirectory(
                title="Select folder containing your media files",
                initialdir=initial_dir
            )
            
            if folder and os.path.exists(folder):
                media_count = self._count_media_files(folder)
                self.source_folder = folder
                folder_name = os.path.basename(folder) or folder
                
                if media_count > 0:
                    count_display = "1000+" if media_count >= 1000 else str(media_count)
                    self.source_label.config(
                        text=f"📂 Source: {folder_name} ({count_display} files)",
                        fg='#238636'
                    )
                else:
                    self.source_label.config(
                        text=f"📂 Source: {folder_name} (No media files found)",
                        fg='#f85149'
                    )
                
                self._save_folder_config('source', folder)
                self._update_start_button_state()
                logger.info(f"Selected source folder: {folder} ({media_count} media files)")
                
        except Exception as e:
            logger.error(f"Error selecting source folder: {str(e)}")
            messagebox.showerror("Error", f"Failed to select source folder: {str(e)}")

    def select_output_folder(self):
        """Select output folder for organized files"""
        try:
            initial_dir = self._load_previous_folder('output')
            
            folder = filedialog.askdirectory(
                title="Select folder where organized files will go",
                initialdir=initial_dir
            )
            
            if folder:
                if not os.access(folder, os.W_OK):
                    raise PermissionError(f"Cannot write to folder: {folder}")
                    
                self.output_folder = folder
                folder_name = os.path.basename(folder) or folder
                self.output_label.config(
                    text=f"📁 Output: {folder_name}",
                    fg='#238636'
                )
                
                self._save_folder_config('output', folder)
                self._update_start_button_state()
                logger.info(f"Selected output folder: {folder}")
                
        except Exception as e:
            logger.error(f"Error selecting output folder: {str(e)}")
            messagebox.showerror("Error", f"Failed to select output folder: {str(e)}")

    def _count_media_files(self, folder_path):
        """Count media files in a folder"""
        try:
            count = 0
            all_extensions = []
            for category in self.supported_extensions.values():
                all_extensions.extend(category)
            
            for root, dirs, files in os.walk(folder_path):
                for file in files:
                    if any(file.lower().endswith(ext) for ext in all_extensions):
                        full_path = os.path.join(root, file)
                        if os.path.exists(full_path) and os.path.getsize(full_path) > 0:
                            count += 1
                            if count >= 1000:
                                return 1000
            return count
        except Exception as e:
            logger.warning(f"Error counting media files: {str(e)}")
            return 0

    def _update_start_button_state(self):
        """Enable/disable start button based on folder selection"""
        try:
            if (self.source_folder and self.output_folder and 
                os.path.exists(self.source_folder) and 
                os.access(self.output_folder, os.W_OK)):
                self.start_button.config(state='normal')
            else:
                self.start_button.config(state='disabled')
        except Exception as e:
            logger.error(f"Error updating start button state: {str(e)}")
            self.start_button.config(state='disabled')

    def load_previous_settings(self):
        """Load previous folder selections from config"""
        try:
            if not os.path.exists(self.config_file):
                return
                
            with open(self.config_file, 'r') as f:
                config = json.load(f)
            
            # Load source folder
            if 'source_folder' in config and os.path.exists(config['source_folder']):
                self.source_folder = config['source_folder']
                folder_name = os.path.basename(self.source_folder) or self.source_folder
                media_count = self._count_media_files(self.source_folder)
                
                if media_count > 0:
                    count_display = "1000+" if media_count >= 1000 else str(media_count)
                    self.source_label.config(
                        text=f"📂 Source: {folder_name} ({count_display} files)",
                        fg='#238636'
                    )
                else:
                    self.source_label.config(
                        text=f"📂 Source: {folder_name} (No media files)",
                        fg='#f85149'
                    )
            
            # Load output folder
            if ('output_folder' in config and 
                os.path.exists(config['output_folder']) and 
                os.access(config['output_folder'], os.W_OK)):
                self.output_folder = config['output_folder']
                folder_name = os.path.basename(self.output_folder) or self.output_folder
                self.output_label.config(
                    text=f"📁 Output: {folder_name}",
                    fg='#238636'
                )
            
            self._update_start_button_state()
            logger.info("Loaded previous settings from config")
                
        except Exception as e:
            logger.warning(f"Could not load previous settings: {str(e)}")

    def _save_folder_config(self, folder_type, folder_path):
        """Save folder selection to config file"""
        try:
            config = {}
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r') as f:
                    config = json.load(f)
            
            config[f'{folder_type}_folder'] = folder_path
            
            with open(self.config_file, 'w') as f:
                json.dump(config, f, indent=2)
                
            logger.info(f"Saved {folder_type} folder to config")
        except Exception as e:
            logger.warning(f"Could not save folder config: {str(e)}")

    def _load_previous_folder(self, folder_type):
        """Load previous folder path for file dialog"""
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r') as f:
                    config = json.load(f)
                
                folder_key = f'{folder_type}_folder'
                if folder_key in config and os.path.exists(config[folder_key]):
                    return os.path.dirname(config[folder_key])
            
            return os.path.expanduser("~")
        except Exception as e:
            logger.warning(f"Could not load previous folder: {str(e)}")
            return os.path.expanduser("~")

    # DUPLICATE DETECTION
    def _get_file_hash(self, file_path):
        """Calculate MD5 hash of file for duplicate detection"""
        try:
            hash_md5 = hashlib.md5()
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_md5.update(chunk)
            return hash_md5.hexdigest()
        except Exception as e:
            logger.warning(f"Could not hash file {file_path}: {str(e)}")
            return None

    def _detect_duplicates(self, media_files):
        """Detect duplicate files by hash and show options"""
        try:
            print("🔍 Checking for duplicates...")
            self.file_hashes = {}
            self.duplicates_found = []
            
            for i, file_path in enumerate(media_files):
                if i % 100 == 0:
                    print(f"Checked {i}/{len(media_files)} files...")
                
                file_hash = self._get_file_hash(file_path)
                if file_hash:
                    if file_hash in self.file_hashes:
                        self.duplicates_found.append({
                            'original': self.file_hashes[file_hash],
                            'duplicate': file_path,
                            'hash': file_hash
                        })
                        print(f"🔄 Duplicate found: {os.path.basename(file_path)}")
                    else:
                        self.file_hashes[file_hash] = file_path
            
            if self.duplicates_found:
                self._show_duplicate_dialog()
            else:
                print("✅ No duplicates found!")
                
        except Exception as e:
            logger.error(f"Error detecting duplicates: {str(e)}")

    def _show_duplicate_dialog(self):
        """Show dialog for handling found duplicates"""
        try:
            dup_count = len(self.duplicates_found)
            
            dialog = tk.Toplevel(self.root)
            dialog.title("Duplicates Found")
            dialog.geometry("500x400")
            dialog.configure(bg='#0d1117')
            dialog.transient(self.root)
            dialog.grab_set()
            
            tk.Label(dialog, text=f"🔄 {dup_count} Duplicates Found", 
                    bg='#0d1117', fg='#f85149', 
                    font=('Arial', 16, 'bold')).pack(pady=20)
            
            # List frame
            list_frame = tk.Frame(dialog, bg='#161b22', relief=tk.RAISED, bd=1)
            list_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
            
            canvas = tk.Canvas(list_frame, bg='#161b22', highlightthickness=0)
            scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
            scrollable_frame = tk.Frame(canvas, bg='#161b22')
            
            canvas.configure(yscrollcommand=scrollbar.set)
            canvas.bind('<Configure>', 
                       lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
            
            canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
            
            # Add duplicate entries (show first 10)
            for i, dup in enumerate(self.duplicates_found[:10]):
                dup_frame = tk.Frame(scrollable_frame, bg='#21262d', relief=tk.FLAT, bd=1)
                dup_frame.pack(fill=tk.X, pady=2, padx=5)
                
                original_name = os.path.basename(dup['original'])
                duplicate_name = os.path.basename(dup['duplicate'])
                
                tk.Label(dup_frame, text=f"Original: {original_name}", 
                        bg='#21262d', fg='#238636', 
                        font=('Arial', 10)).pack(anchor='w', padx=5)
                tk.Label(dup_frame, text=f"Duplicate: {duplicate_name}", 
                        bg='#21262d', fg='#f85149', 
                        font=('Arial', 10)).pack(anchor='w', padx=5)
            
            if len(self.duplicates_found) > 10:




                tk.Label(scrollable_frame, 
                        text=f"... and {len(self.duplicates_found) - 10} more", 
                        bg='#161b22', fg='#8b949e', 
                        font=('Arial', 10)).pack(pady=5)
            
            canvas.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
            # Buttons
            button_frame = tk.Frame(dialog, bg='#0d1117')
            button_frame.pack(pady=20)
            
            def delete_duplicates():
                self._handle_duplicates('delete')
                dialog.destroy()
            
            def keep_all():
                self._handle_duplicates('keep')
                dialog.destroy()
            
            def auto_skip():
                self._handle_duplicates('skip')
                dialog.destroy()
            
            tk.Button(button_frame, text="🗑️ Delete Duplicates", 
                     command=delete_duplicates, bg='#da3633', fg='white', 
                     font=('Arial', 12, 'bold')).pack(side=tk.LEFT, padx=10)
            tk.Button(button_frame, text="📁 Keep All", 
                     command=keep_all, bg='#238636', fg='white', 
                     font=('Arial', 12, 'bold')).pack(side=tk.LEFT, padx=10)
            tk.Button(button_frame, text="⏭️ Auto-Skip", 
                     command=auto_skip, bg='#8b949e', fg='white', 
                     font=('Arial', 12, 'bold')).pack(side=tk.LEFT, padx=10)
            
        except Exception as e:
            logger.error(f"Error showing duplicate dialog: {str(e)}")

    def _handle_duplicates(self, action):
        """Handle user's choice for duplicates"""
        try:
            if action == 'delete':
                deleted_count = 0
                for dup in self.duplicates_found:
                    try:
                        os.remove(dup['duplicate'])
                        deleted_count += 1
                        logger.info(f"Deleted duplicate: {dup['duplicate']}")
                    except Exception as e:
                        logger.error(f"Could not delete {dup['duplicate']}: {str(e)}")
                
                print(f"🗑️ Deleted {deleted_count} duplicate files")
                messagebox.showinfo("Duplicates Handled", 
                                   f"Deleted {deleted_count} duplicate files")
                
            elif action == 'skip':
                self.auto_skip_files = [dup['duplicate'] for dup in self.duplicates_found]
                print(f"⏭️ Will auto-skip {len(self.auto_skip_files)} duplicate files")
                
        except Exception as e:
            logger.error(f"Error handling duplicates: {str(e)}")
            messagebox.showerror("Error", f"Error handling duplicates: {str(e)}")

    # MAIN APPLICATION FLOW
    def get_all_media_files(self):
        """Scan source folder for supported media files, sorted by date"""
        media_files = []
        all_extensions = []
        
        for category in self.supported_extensions.values():
            all_extensions.extend(category)
        
        try:
            for root, dirs, files in os.walk(self.source_folder):
                for file in files:
                    try:
                        if any(file.lower().endswith(ext) for ext in all_extensions):
                            full_path = os.path.join(root, file)
                            if (os.path.exists(full_path) and 
                                os.access(full_path, os.R_OK) and 
                                os.path.getsize(full_path) > 0):
                                media_files.append(full_path)
                    except Exception as e:
                        logger.warning(f"Error processing file {file}: {str(e)}")
                        continue
        except Exception as e:
            logger.error(f"Error scanning files: {str(e)}")
            raise
        
        # Sort files by creation time (oldest first)
        try:
            media_files.sort(key=lambda x: os.path.getctime(x))
            logger.info(f"Found {len(media_files)} valid media files, sorted by date")
        except Exception as e:
            logger.warning(f"Error sorting files by date: {str(e)}, using alphabetical sort")
            media_files.sort()
        
        return media_files

    def start_swiping(self):
        """Start the swiping interface"""
        try:
            if not self.source_folder or not self.output_folder:
                messagebox.showerror("Error", "Please select both source and output folders!")
                return
            
            if not os.path.exists(self.source_folder):
                messagebox.showerror("Error", f"Source folder does not exist: {self.source_folder}")
                return
            
            # Create output structure
            self._create_output_structure()
            
            # Get media files
            self.media_files = self.get_all_media_files()
            if not self.media_files:
                messagebox.showerror("Error", "No supported media files found in selected folder!")
                return
            
            # Detect duplicates
            self._detect_duplicates(self.media_files)
            
            # Re-get files in case duplicates were deleted
            self.media_files = self.get_all_media_files()
            if not self.media_files:
                messagebox.showerror("Error", "No media files remaining after duplicate handling!")
                return
            
            # Reset state
            self.skip_count = 0
            self.processed_count = 0
            self.current_index = 0
            self.recent_actions = []
            self.recent_file_moves = []
            
            # Switch to swiper interface
            self.setup_frame.pack_forget()
            self.swiper_frame.pack(fill=tk.BOTH, expand=True)
            
            # Load first file
            self._safe_load_current_file()
            
            logger.info(f"Started swiping with {len(self.media_files)} files")
            
        except Exception as e:
            logger.error(f"Error starting swiping: {str(e)}")
            messagebox.showerror("Error", f"Failed to start: {str(e)}")

    def _safe_load_current_file(self):
        """Safely load current file"""
        try:
            if self.current_index >= len(self.media_files):
                self._show_completion_stats()
                return
            
            self.current_file = self.media_files[self.current_index]
            
            # Auto-skip duplicates
            if hasattr(self, 'auto_skip_files') and self.current_file in self.auto_skip_files:
                logger.info(f"Auto-skipping duplicate: {self.current_file}")
                self.skip_file()
                return
            
            # Clear previous content
            for widget in self.media_container.winfo_children():
                widget.destroy()
            
            # Update UI
            filename = os.path.basename(self.current_file)
            filesize = self._get_file_size(self.current_file)
            category = self._get_file_category(self.current_file)
            
            self.file_info.config(text=f"📄 {filename} ({filesize}) • {category.title()}")
            self.progress_info.config(text=f"File {self.current_index + 1} of {len(self.media_files)}")
            self.stats_info.config(text=f"Processed: {self.processed_count} • Skipped: {self.skip_count}")
            
            # Update displays
            self._update_queue_display()
            
            # Load media
            if category == 'images':
                self._load_image()
            elif category == 'videos':
                self._load_video_preview()
            else:
                self._load_generic_preview(category)
            
            # Update back button
            if hasattr(self, 'back_button') and self.back_button.winfo_exists():
                self.back_button.config(state='normal' if self.current_index > 0 else 'disabled')
            
        except Exception as e:
            logger.error(f"Error loading file: {str(e)}")
            self._load_error_preview(str(e))

    # MEDIA LOADING AND DISPLAY
    def _load_image(self):
        """Load and display image with multiple fallback strategies"""
        try:
            success = False
            
            # Strategy 1: Standard PIL loading
            try:
                with Image.open(self.current_file) as image:
                    success = self._display_image_safely(image)
            except Exception as e:
                logger.warning(f"Standard PIL loading failed: {str(e)}")
            
            # Strategy 2: Handle transparency issues
            if not success:
                try:
                    with Image.open(self.current_file) as image:
                        if image.mode in ('RGBA', 'LA', 'P'):
                            if image.mode == 'RGBA':
                                background = Image.new('RGB', image.size, (255, 255, 255))
                                background.paste(image, mask=image.split()[-1])
                                image = background
                            elif image.mode == 'LA':
                                background = Image.new('RGB', image.size, (255, 255, 255))
                                grayscale = image.convert('L')
                                rgb_image = Image.merge('RGB', (grayscale, grayscale, grayscale))
                                if len(image.split()) > 1:
                                    background.paste(rgb_image, mask=image.split()[-1])
                                else:
                                    background.paste(rgb_image)
                                image = background
                            elif image.mode == 'P':
                                if 'transparency' in image.info:
                                    image = image.convert('RGBA')
                                    background = Image.new('RGB', image.size, (255, 255, 255))
                                    background.paste(image, mask=image.split()[-1])
                                    image = background
                                else:
                                    image = image.convert('RGB')
                        elif image.mode != 'RGB':
                            image = image.convert('RGB')
                        
                        success = self._display_image_safely(image)
                except Exception as e:
                    logger.warning(f"RGB conversion strategy failed: {str(e)}")
            
            if not success:
                raise Exception("All image loading strategies failed")
                
        except Exception as e:
            logger.error(f"Error loading image: {str(e)}")
            self._load_image_preview()

    def _display_image_safely(self, image):
        """Display PIL image with proper resizing for practical container"""
        try:
            container_width = 660   # Adjusted for practical container
            container_height = 360  # Adjusted for practical container
            
            if image.width == 0 or image.height == 0:
                raise ValueError("Invalid image dimensions")
            
            image_ratio = image.width / image.height
            container_ratio = container_width / container_height
            
            if image_ratio > container_ratio:
                new_width = container_width
                new_height = max(1, int(container_width / image_ratio))
            else:
                new_height = container_height
                new_width = max(1, int(container_height * image_ratio))
            
            resized_image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(resized_image)
            
            label = tk.Label(self.media_container, image=photo, bg='#000000')
            label.image = photo  # Keep reference
            label.pack(expand=True)
            
            return True
            
        except Exception as e:
            logger.error(f"Error displaying image: {str(e)}")
            return False

    def _load_image_preview(self):
        """Load image preview placeholder"""
        filename = os.path.basename(self.current_file)
        
        info_frame = tk.Frame(self.media_container, bg='#000000')
        info_frame.pack(expand=True)
        
        tk.Label(info_frame, text="🖼️", bg='#000000', fg='white',
                font=('Arial', 64)).pack(pady=20)
        
        tk.Label(info_frame, text=filename, bg='#000000', fg='white',
                font=('Arial', 16, 'bold'), wraplength=500).pack(pady=10)
        
        tk.Button(info_frame, text="👁️ Open in System Viewer",
                 command=self.system_preview, bg='#238636', fg='white',
                 font=('Arial', 12, 'bold'), relief=tk.FLAT,
                 padx=15, pady=8).pack(pady=20)

    def _load_video_preview(self):
        """Load video preview with native playback if available"""
        try:
            if self.cv2_support and self._load_video_native():
                return
        except Exception as e:
            logger.warning(f"Native video loading failed: {str(e)}")
        
        self._load_video_placeholder()

    def _load_video_native(self):
        """Load video with OpenCV for native playback"""
        try:
            if not self.cv2_support or cv2 is None:
                return False
                
            cap = cv2.VideoCapture(self.current_file)
            
            if not cap.isOpened():
                logger.warning(f"OpenCV cannot open video: {self.current_file}")
                return False
            
            # Get video properties
            fps = cap.get(cv2.CAP_PROP_FPS) or 30
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration = frame_count / fps if fps > 0 else 0
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            
            # Try to get a good frame
            frames_to_try = [0, int(frame_count * 0.1), int(frame_count * 0.25), int(frame_count * 0.5)]
            frame_rgb = None
            
            for frame_num in frames_to_try:
                if frame_num < frame_count:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        break
            
            cap.release()
            
            if frame_rgb is None:
                logger.warning(f"Could not extract frame from video: {self.current_file}")
                return False
            
            # Create display
            video_frame = tk.Frame(self.media_container, bg='#000000')
            video_frame.pack(expand=True, fill=tk.BOTH)
            
            # Resize frame to fit container
            container_width = 660   # Adjusted for practical container
            container_height = 300  # Leave room for controls
            
            h, w = frame_rgb.shape[:2]
            aspect_ratio = w / h
            
            if aspect_ratio > container_width / container_height:
                new_width = container_width
                new_height = int(container_width / aspect_ratio)
            else:
                new_height = container_height
                new_width = int(container_height * aspect_ratio)
            
            frame_resized = cv2.resize(frame_rgb, (new_width, new_height))
            pil_image = Image.fromarray(frame_resized)
            photo = ImageTk.PhotoImage(pil_image)
            
            video_label = tk.Label(video_frame, image=photo, bg='#000000')
            video_label.image = photo
            video_label.pack(expand=True)
            
            # Info and controls
            info_frame = tk.Frame(video_frame, bg='#000000')
            info_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=10)
            
            filename = os.path.basename(self.current_file)
            info_text = f"🎬 {filename}\n{width}×{height} • {duration:.1f}s • {fps:.1f} fps"
            tk.Label(info_frame, text=info_text, 
                    bg='#000000', fg='#58a6ff', 
                    font=('Arial', 12), justify=tk.CENTER).pack(pady=5)
            
            control_frame = tk.Frame(info_frame, bg='#000000')
            control_frame.pack()
            
            tk.Button(control_frame, text="▶️ Play Video",
                     command=self.system_preview, bg='#238636', fg='white',
                     font=('Arial', 14, 'bold'), relief=tk.FLAT,
                     padx=20, pady=8).pack(side=tk.LEFT, padx=10)
            
            if platform.system() == 'Darwin':
                tk.Button(control_frame, text="📁 Show in Finder",
                         command=lambda: self._show_in_finder(self.current_file),
                         bg='#6f42c1', fg='white',
                         font=('Arial', 12), relief=tk.FLAT,
                         padx=15, pady=8).pack(side=tk.LEFT, padx=10)
            
            return True
            
        except Exception as e:
            logger.error(f"Enhanced video loading failed: {str(e)}")
            return False

    def _load_video_placeholder(self):
        """Fallback video placeholder"""
        filename = os.path.basename(self.current_file)
        
        info_frame = tk.Frame(self.media_container, bg='#000000')
        info_frame.pack(expand=True)
        
        tk.Label(info_frame, text="🎬", bg='#000000', fg='white',
                font=('Arial', 64)).pack(pady=20)
        
        tk.Label(info_frame, text=filename, bg='#000000', fg='white',
                font=('Arial', 16, 'bold'), wraplength=500).pack(pady=10)
        
        tk.Label(info_frame, text="Video file detected", 
                bg='#000000', fg='#58a6ff', font=('Arial', 12)).pack(pady=5)
        
        tk.Button(info_frame, text="▶️ Play Video",
                 command=self.system_preview, bg='#238636', fg='white',
                 font=('Arial', 14, 'bold'), relief=tk.FLAT,
                 padx=20, pady=10).pack(pady=20)

    def _load_generic_preview(self, category):
        """Load generic preview for other file types"""
        filename = os.path.basename(self.current_file)
        
        info_frame = tk.Frame(self.media_container, bg='#000000')
        info_frame.pack(expand=True)
        
        icons = {
            'audio': '🎵',
            'documents': '📄',
            'archives': '📦',
            'other': '📁'
        }
        
        icon = icons.get(category, '📁')
        
        tk.Label(info_frame, text=icon, bg='#000000', fg='white',
                font=('Arial', 64)).pack(pady=20)
        
        tk.Label(info_frame, text=filename, bg='#000000', fg='white',
                font=('Arial', 16, 'bold'), wraplength=500).pack(pady=10)
        
        tk.Label(info_frame, text=f"{category.title()} File",
                bg='#000000', fg='#58a6ff', font=('Arial', 14)).pack(pady=5)
        
        tk.Button(info_frame, text="👁️ Open",
                 command=self.system_preview, bg='#238636', fg='white',
                 font=('Arial', 14, 'bold'), relief=tk.FLAT,
                 padx=20, pady=10).pack(pady=20)

    def _load_error_preview(self, error_msg):
        """Load error preview"""
        info_frame = tk.Frame(self.media_container, bg='#000000')
        info_frame.pack(expand=True)
        
        tk.Label(info_frame, text="❌", bg='#000000', fg='#f85149',
                font=('Arial', 64)).pack(pady=20)
        
        tk.Label(info_frame, text=f"Error: {error_msg}", bg='#000000', fg='#f85149',
                font=('Arial', 14), justify=tk.CENTER, wraplength=500).pack(pady=10)
        
        tk.Label(info_frame, text="Use SKIP to continue",
                bg='#000000', fg='#8b949e', font=('Arial', 12)).pack(pady=10)

    # QUEUE AND THUMBNAIL MANAGEMENT
    def _update_queue_display(self):
        """Update queue thumbnails and position"""
        try:
            if self.media_files:
                pos_text = f"{self.current_index + 1} / {len(self.media_files)}"
                self.queue_position.config(text=pos_text)
            
            self._generate_queue_thumbnails()
            
        except Exception as e:
            logger.error(f"Error updating queue display: {str(e)}")

    def _generate_queue_thumbnails(self):
        """Generate thumbnails for queue display"""
        try:
            # Clear existing thumbnails
            for widget in self.queue_inner_frame.winfo_children():
                widget.destroy()
            
            # Generate thumbnails for current + next 5 files
            start_idx = self.current_index
            end_idx = min(len(self.media_files), self.current_index + 6)
            
            for i in range(start_idx, end_idx):
                try:
                    file_path = self.media_files[i]
                    self._create_queue_item(file_path, i, i == self.current_index)
                except Exception as e:
                    logger.warning(f"Error creating thumbnail for index {i}: {str(e)}")
                    continue
                    
        except Exception as e:
            logger.error(f"Error generating queue thumbnails: {str(e)}")

    def _create_queue_item(self, file_path, index, is_current):
        """Create individual queue item widget"""
        try:
            filename = os.path.basename(file_path)
            file_ext = os.path.splitext(file_path)[1].lower()
            
            item_frame = tk.Frame(self.queue_inner_frame, 
                                bg='#0d1421' if is_current else '#21262d',
                                relief=tk.RAISED if is_current else tk.FLAT,
                                bd=2 if is_current else 1)
            item_frame.pack(fill=tk.X, pady=2, padx=2)
            
            # Try to create thumbnail
            thumbnail = self._create_thumbnail(file_path, file_ext)
            
            if thumbnail:
                thumb_label = tk.Label(item_frame, image=thumbnail,
                                     bg='#0d1421' if is_current else '#21262d')
                thumb_label.image = thumbnail
                thumb_label.pack(pady=2)
                thumb_label.bind("<Button-1>", lambda e: self._jump_to_file(index))
            else:
                # Fallback icon
                icon = self._get_file_icon(file_ext)
                icon_label = tk.Label(item_frame, text=icon, 
                                    bg='#0d1421' if is_current else '#21262d',
                                    fg='white', font=('Arial', 20))
                icon_label.pack(pady=2)
                icon_label.bind("<Button-1>", lambda e: self._jump_to_file(index))
            
            # Filename (truncated)
            display_name = filename[:12] + "..." if len(filename) > 15 else filename
            name_label = tk.Label(item_frame, text=display_name,
                                bg='#0d1421' if is_current else '#21262d',
                                fg='#58a6ff' if is_current else '#8b949e',
                                font=('Arial', 8), wraplength=120)
            name_label.pack(pady=(0, 2))
            name_label.bind("<Button-1>", lambda e: self._jump_to_file(index))
            
            item_frame.bind("<Button-1>", lambda e: self._jump_to_file(index))
            
        except Exception as e:
            logger.error(f"Error creating queue item: {str(e)}")

    def _create_thumbnail(self, file_path, file_ext):
        """Create thumbnail for file"""
        try:
            thumbnail_size = (60, 45)
            
            if file_ext in self.supported_extensions['images']:
                with Image.open(file_path) as img:
                    if img.mode in ('RGBA', 'LA'):
                        background = Image.new('RGB', img.size, (255, 255, 255))
                        if img.mode == 'RGBA':
                            background.paste(img, mask=img.split()[-1])
                        else:
                            if len(img.split()) > 1:
                                background.paste(img, mask=img.split()[-1])
                            else:
                                background.paste(img)
                        img = background
                    elif img.mode != 'RGB':
                        img = img.convert('RGB')
                    
                    img.thumbnail(thumbnail_size, Image.Resampling.LANCZOS)
                    return ImageTk.PhotoImage(img)
                    
            elif (file_ext in self.supported_extensions['videos'] and 
                  self.cv2_support and cv2 is not None):
                cap = cv2.VideoCapture(file_path)
                if cap.isOpened():
                    ret, frame = cap.read()
                    if ret:
                        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        img = Image.fromarray(frame_rgb)
                        img.thumbnail(thumbnail_size, Image.Resampling.LANCZOS)
                        cap.release()
                        return ImageTk.PhotoImage(img)
                cap.release()
            
            return None
            
        except Exception as e:
            logger.warning(f"Failed to create thumbnail for {file_path}: {str(e)}")
            return None

    def _get_file_icon(self, file_ext):
        """Get icon for file type"""
        if file_ext in self.supported_extensions['images']:
            return "🖼️"
        elif file_ext in self.supported_extensions['videos']:
            return "🎬"
        elif file_ext in self.supported_extensions['audio']:
            return "🎵"
        elif file_ext in self.supported_extensions['documents']:
            return "📄"
        elif file_ext in self.supported_extensions['archives']:
            return "📦"
        else:
            return "📁"

    def _jump_to_file(self, index):
        """Jump to specific file in queue"""
        try:
            if 0 <= index < len(self.media_files):
                self.current_index = index
                logger.info(f"Jumped to file {index + 1}")
                self._safe_load_current_file()
        except Exception as e:
            logger.error(f"Error jumping to file: {str(e)}")

    # RECENT ACTIONS MANAGEMENT
    def _add_recent_action(self, action, filename, destination):
        """Add action to recent actions display with full path tracking"""
        try:
            # Add to recent actions list
            action_info = {
                'action': action,
                'filename': filename,
                'destination': destination,
                'timestamp': time.time()
            }
            self.recent_actions.insert(0, action_info)
            
            # Keep only last 3 actions
            if len(self.recent_actions) > 3:
                self.recent_actions = self.recent_actions[:3]
            
            # Track full file moves with complete paths
            if action in ['WANT', "DON'T WANT"]:
                full_destination_path = os.path.join(self.output_folder, destination, filename)
                move_info = {
                    'action': action,
                    'original_path': self.current_file,
                    'new_path': full_destination_path,
                    'timestamp': time.time()
                }
                self.recent_file_moves.insert(0, move_info)
                
                # Keep only last 5 moves
                if len(self.recent_file_moves) > 5:
                    self.recent_file_moves = self.recent_file_moves[:5]
            
            # Update display
            self._update_recent_actions_display()
            
        except Exception as e:
            logger.error(f"Error adding recent action: {str(e)}")

    def _show_in_finder(self, file_path):
        """Show file in Finder (macOS) or equivalent"""
        try:
            if platform.system() == 'Darwin':  # macOS
                subprocess.run(['open', '-R', file_path])
            elif platform.system() == 'Windows':
                subprocess.run(['explorer', '/select,', file_path])
            else:  # Linux
                subprocess.run(['xdg-open', os.path.dirname(file_path)])
        except Exception as e:
            logger.error(f"Error showing file in system: {str(e)}")

    def _update_recent_actions_display(self):
        """Update the recent actions display with full paths and clickable links"""
        try:
            # Clear existing actions
            for widget in self.recent_frame.winfo_children():
                widget.destroy()
            
            # Add recent file moves (with full paths) first
            if self.recent_file_moves:
                tk.Label(self.recent_frame, text="📁 Recent Moves:", 
                        bg='#161b22', fg='#58a6ff', 
                        font=('Arial', 9, 'bold')).pack(anchor='w', padx=2, pady=(5,2))
                
                for move_info in self.recent_file_moves[:2]:
                    move_frame = tk.Frame(self.recent_frame, bg='#0d1421', relief=tk.FLAT, bd=1)
                    move_frame.pack(fill=tk.X, pady=1, padx=2)
                    
                    # Action icon
                    icon = "✅" if move_info['action'] == "WANT" else "❌"
                    tk.Label(move_frame, text=f"{icon} {move_info['action']}", 
                            bg='#0d1421', fg='#f0f6fc',
                            font=('Arial', 8, 'bold')).pack(anchor='w', padx=3, pady=1)
                    
                    # Clickable file path (truncated)
                    file_path = move_info['new_path']
                    display_path = file_path
                    if len(display_path) > 25:
                        display_path = "..." + display_path[-22:]
                    
                    path_label = tk.Label(move_frame, text=display_path,
                                        bg='#0d1421', fg='#58a6ff',
                                        font=('Arial', 7), cursor='hand2')
                    path_label.pack(anchor='w', padx=3)
                    
                    # Make path clickable
                    def on_path_click(path=file_path):
                        try:
                            self._show_in_finder(path)
                        except Exception as e:
                            # Copy to clipboard as fallback
                            self.root.clipboard_clear()
                            self.root.clipboard_append(path)
                            print(f"📋 Copied to clipboard: {path}")
                    
                    path_label.bind("<Button-1>", lambda e, path=file_path: on_path_click(path))
                    
                    # Add tooltip with full path
                    def create_tooltip(widget, text):
                        def on_enter(event):
                            tooltip = tk.Toplevel()
                            tooltip.wm_overrideredirect(True)
                            tooltip.wm_geometry(f"+{event.x_root+10}+{event.y_root+10}")
                            label = tk.Label(tooltip, text=text, background='#161b22', 
                                           foreground='#f0f6fc', font=('Arial', 8),
                                           wraplength=300)
                            label.pack()
                            widget.tooltip = tooltip
                        
                        def on_leave(event):
                            if hasattr(widget, 'tooltip'):
                                widget.tooltip.destroy()
                                del widget.tooltip
                        
                        widget.bind("<Enter>", on_enter)
                        widget.bind("<Leave>", on_leave)
                    
                    create_tooltip(path_label, file_path)
            
            # Add regular recent actions
            if self.recent_actions:
                if self.recent_file_moves:  # Add separator if we showed moves
                    sep = tk.Frame(self.recent_frame, bg='#8b949e', height=1)
                    sep.pack(fill=tk.X, pady=3, padx=5)
                
                for action_info in self.recent_actions[:2]:
                    action_frame = tk.Frame(self.recent_frame, bg='#21262d', relief=tk.FLAT, bd=1)
                    action_frame.pack(fill=tk.X, pady=1, padx=2)
                    
                    # Action icon and text
                    action_text = action_info['action']
                    icon = "✅" if action_text == "WANT" else "❌" if action_text == "DON'T WANT" else "⏭️"
                    
                    tk.Label(action_frame, text=f"{icon} {action_text}", 
                            bg='#21262d', fg='#f0f6fc',
                            font=('Arial', 8, 'bold')).pack(anchor='w', padx=3, pady=1)
                    
                    # Filename (truncated)
                    filename = action_info['filename']
                    if len(filename) > 18:
                        filename = filename[:15] + "..."
                    
                    tk.Label(action_frame, text=filename,
                            bg='#21262d', fg='#8b949e',
                            font=('Arial', 7)).pack(anchor='w', padx=3)
                
        except Exception as e:
            logger.error(f"Error updating recent actions display: {str(e)}")

    # UTILITY FUNCTIONS
    def _get_file_category(self, file_path):
        """Determine file category based on extension"""
        try:
            file_ext = os.path.splitext(file_path)[1].lower()
            for category, extensions in self.supported_extensions.items():
                if file_ext in extensions:
                    return category
            return 'other'
        except Exception:
            return 'other'

    def _get_file_size(self, filepath):
        """Get human-readable file size"""
        try:
            if not os.path.exists(filepath):
                return "File not found"
            size = os.path.getsize(filepath)
            for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
                if size < 1024.0:
                    return f"{size:.1f} {unit}"
                size /= 1024.0
            return f"{size:.1f} PB"
        except Exception:
            return "Size unknown"

    # ACTION HANDLERS
    def accept_file(self):
        """Move file to WANT folder"""
        try:
            if not self.current_file:
                return
                
            filename = os.path.basename(self.current_file)
            category = self._get_file_category(self.current_file)
            category_folder = category.title()
            destination = os.path.join(self.output_folder, "WANT", category_folder)
            
            if self._move_file_safely(destination):
                self.processed_count += 1
                logger.info(f"Accepted file: {self.current_file}")
                self._add_recent_action("WANT", filename, f"WANT/{category_folder}")
                self.next_file()
                
        except Exception as e:
            logger.error(f"Error accepting file: {str(e)}")
            messagebox.showerror("Error", f"Cannot accept file: {str(e)}")

    def reject_file(self):
        """Move file to DON'T WANT folder"""
        try:
            if not self.current_file:
                return
                
            filename = os.path.basename(self.current_file)
            category = self._get_file_category(self.current_file)
            category_folder = category.title()
            destination = os.path.join(self.output_folder, "DONT_WANT", category_folder)
            
            if self._move_file_safely(destination):
                self.processed_count += 1
                logger.info(f"Rejected file: {self.current_file}")
                self._add_recent_action("DON'T WANT", filename, f"DONT_WANT/{category_folder}")
                self.next_file()
                
        except Exception as e:
            logger.error(f"Error rejecting file: {str(e)}")
            messagebox.showerror("Error", f"Cannot reject file: {str(e)}")

    def skip_file(self):
        """Skip current file without moving it"""
        try:
            if not self.current_file:
                return
                
            filename = os.path.basename(self.current_file)
            self.skip_count += 1
            logger.info(f"Skipped file: {self.current_file}")
            self._add_recent_action("SKIP", filename, "Not moved")
            self.next_file()
            
        except Exception as e:
            logger.error(f"Error skipping file: {str(e)}")
            messagebox.showerror("Error", f"Cannot skip file: {str(e)}")

    def go_back(self):
        """Go back to previous file"""
        try:
            if self.current_index > 0:
                self.current_index -= 1
                logger.info(f"Going back to file {self.current_index + 1}")
                self._safe_load_current_file()
            else:
                messagebox.showinfo("Info", "Already at first file!")
                
        except Exception as e:
            logger.error(f"Error going back: {str(e)}")
            messagebox.showerror("Error", f"Cannot go back: {str(e)}")

    def next_file(self):
        """Move to next file"""
        try:
            self.current_index += 1
            self._safe_load_current_file()
        except Exception as e:
            logger.error(f"Error moving to next file: {str(e)}")
            messagebox.showerror("Error", f"Cannot load next file: {str(e)}")

    def reload_current(self):
        """Reload current file"""
        try:
            logger.info("Reloading current file")
            self._safe_load_current_file()
        except Exception as e:
            logger.error(f"Error reloading file: {str(e)}")
            messagebox.showerror("Error", f"Failed to reload: {str(e)}")

    def system_preview(self):
        """Open file with system default application"""
        try:
            if not self.current_file or not os.path.exists(self.current_file):
                messagebox.showerror("Error", "No valid file to preview")
                return
                
            if platform.system() == 'Darwin':  # macOS
                subprocess.Popen(['open', self.current_file])
            elif platform.system() == 'Windows':
                os.startfile(self.current_file)
            else:  # Linux
                subprocess.Popen(['xdg-open', self.current_file])
                
            logger.info(f"Opened file with system viewer: {self.current_file}")
            
        except Exception as e:
            logger.error(f"Error opening file with system viewer: {str(e)}")
            messagebox.showerror("Error", f"Cannot open file: {str(e)}")

    def show_stats(self):
        """Show detailed statistics"""
        try:
            remaining = len(self.media_files) - self.current_index - 1
            percent_complete = ((self.current_index + 1) / len(self.media_files)) * 100
            
            stats_msg = f"""📊 Statistics:
            
Total Files: {len(self.media_files)}
Current Position: {self.current_index + 1}
Remaining: {remaining}
Progress: {percent_complete:.1f}%

Processed: {self.processed_count}
Skipped: {self.skip_count}

Current File: {os.path.basename(self.current_file) if self.current_file else 'None'}"""
            
            messagebox.showinfo("Statistics", stats_msg)
            
        except Exception as e:
            logger.error(f"Error showing stats: {str(e)}")
            messagebox.showerror("Error", f"Cannot show stats: {str(e)}")

    def _show_completion_stats(self):
        """Show completion statistics"""
        try:
            stats_msg = f"""🎉 Session Complete!
            
Total Files Processed: {len(self.media_files)}
Files Organized: {self.processed_count}
Files Skipped: {self.skip_count}

Your files have been organized in:
{self.output_folder}"""
            
            messagebox.showinfo("Session Complete!", stats_msg)
            self.back_to_setup()
            
        except Exception as e:
            logger.error(f"Error showing completion stats: {str(e)}")
            self.back_to_setup()

    def back_to_setup(self):
        """Return to setup screen"""
        try:
            self.swiper_frame.pack_forget()
            self.setup_frame.pack(fill=tk.X, pady=(0, 20))
            
            # Reset state
            self.media_files = []
            self.current_file = None
            self.current_index = 0
            self.skip_count = 0
            self.processed_count = 0
            self.recent_actions = []
            self.recent_file_moves = []
            
            logger.info("Returned to setup screen")
            
        except Exception as e:
            logger.error(f"Error returning to setup: {str(e)}")

    def _move_file_safely(self, destination_folder):
        """Safely move file with error handling"""
        try:
            if not os.path.exists(destination_folder):
                os.makedirs(destination_folder, exist_ok=True)
                logger.info(f"Created destination folder: {destination_folder}")
                
            if not os.access(destination_folder, os.W_OK):
                error_msg = f"Permission denied: Cannot write to '{os.path.basename(destination_folder)}' folder"
                logger.error(error_msg)
                messagebox.showerror("File Move Failed", error_msg)
                return False
            
            filename = os.path.basename(self.current_file)
            destination_path = os.path.join(destination_folder, filename)
            
            # Check if source file still exists
            if not os.path.exists(self.current_file):
                error_msg = f"Source file no longer exists: {filename}"
                logger.error(error_msg)
                messagebox.showerror("File Move Failed", error_msg)
                return False
            
            # Handle duplicate filenames
            counter = 1
            base_name, ext = os.path.splitext(filename)
            
            while os.path.exists(destination_path):
                new_filename = f"{base_name}_{counter}{ext}"
                destination_path = os.path.join(destination_folder, new_filename)
                counter += 1
                if counter > 1000:  # Prevent infinite loop
                    timestamp = int(time.time())
                    new_filename = f"{base_name}_{timestamp}{ext}"
                    destination_path = os.path.join(destination_folder, new_filename)
                    break
            
            # Attempt the move
            try:
                shutil.move(self.current_file, destination_path)
                logger.info(f"Successfully moved file to: {destination_path}")
                
                # Verify the move was successful
                if os.path.exists(destination_path) and not os.path.exists(self.current_file):
                    return True
                else:
                    raise Exception("Move operation appeared to succeed but file verification failed")
                    
            except Exception as e:
                logger.error(f"Move error: {str(e)}")
                messagebox.showerror("File Move Failed", 
                                   f"Failed to move file: {str(e)}\n\nTry SKIP instead.")
                return False
                
        except Exception as e:
            error_msg = f"Unexpected error moving file: {str(e)}"
            logger.error(error_msg)
            messagebox.showerror("Move Failed", error_msg)
            return False

    def _create_output_structure(self):
        """Create organized folder structure"""
        try:
            want_base = os.path.join(self.output_folder, "WANT")
            dont_want_base = os.path.join(self.output_folder, "DONT_WANT")
            
            categories = ['Images', 'Videos', 'Audio', 'Documents', 'Archives', 'Other']
            
            for base_folder in [want_base, dont_want_base]:
                os.makedirs(base_folder, exist_ok=True)
                if not os.access(base_folder, os.W_OK):
                    raise PermissionError(f"Cannot write to {base_folder}")
                    
                for category in categories:
                    category_path = os.path.join(base_folder, category)
                    os.makedirs(category_path, exist_ok=True)
                    if not os.access(category_path, os.W_OK):
                        raise PermissionError(f"Cannot write to {category_path}")
            
            logger.info("Successfully created output folder structure")
        except Exception as e:
            logger.error(f"Error creating output structure: {str(e)}")
            raise


def main():
    """Main application entry point"""
    try:
        print("Starting Media Swiper Pro...")
        
        root = tk.Tk()
        app = MediaSwiper(root)
        
        # Center window on screen
        root.update_idletasks()
        x = (root.winfo_screenwidth() // 2) - (root.winfo_width() // 2)
        y = (root.winfo_screenheight() // 2) - (root.winfo_height() // 2)
        root.geometry(f"+{x}+{y}")
        
        print("✅ Application started successfully!")
        print("Close the window when done.")
        
        logger.info("Starting Media Swiper Pro")
        root.mainloop()
        
        print("✅ Application closed successfully")
        
    except Exception as e:
        print(f"❌ Critical error: {str(e)}")
        logger.critical(f"Critical error starting application: {str(e)}")
        traceback.print_exc()
        try:
            messagebox.showerror("Critical Error", f"Failed to start application: {str(e)}")
        except:
            print(f"CRITICAL ERROR: {str(e)}")


if __name__ == "__main__":
    main()#!/usr/bin/env python3
