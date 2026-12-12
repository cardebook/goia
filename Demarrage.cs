using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Management;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security;
using System.Text;
using System.Windows.Forms;
using Microsoft.Win32;

namespace AuBonLivreDemarrage
{
    internal static class Program
    {
        internal const string UserRun = @"Software\Microsoft\Windows\CurrentVersion\Run";
        internal const string BackupRoot = @"Software\AuBonLivre\Demarrage\Sauvegardes";
        internal static readonly string BackupDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "AuBonLivre", "Demarrage", "Raccourcis_desactives");

        [STAThread]
        private static int Main(string[] args)
        {
            if (args.Length > 0 && args[0] == "--self-test")
            {
                try { SelfTest.Run(); return 0; }
                catch (Exception e)
                {
                    try { File.WriteAllText(Path.Combine(Path.GetTempPath(), "ABL_test_error.txt"), e.ToString()); }
                    catch { }
                    return 2;
                }
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new MainForm());
            return 0;
        }

        internal static bool IsAI(string text)
        {
            string s = (text ?? "").ToLowerInvariant();
            return new string[] { "nova", "ollama", "lm studio", "lmstudio", "gpt4all", "comfyui",
                "stable diffusion", "stable-diffusion", "open webui", "open-webui",
                "kobold", "text-generation-webui", "llama.cpp", "llama-server", "llama-cli",
                "qwen", "lm-studio" }.Any(s.Contains);
        }

        internal static bool IsProtected(string text)
        {
            string s = (text ?? "").ToLowerInvariant().Replace('/', '\\');
            return new string[] { @"\windows\", "microsoft", "securityhealth", "defender",
                "msmpeng", "antivirus", "antimalware", "malwarebytes", "crowdstrike",
                "sentinelone", "bitdefender", "kaspersky", "norton", "avast",
                "avira", "eset", "realtek", "synaptics", "intel", "hp hotkey",
                "hp system event", "hp security" }.Any(s.Contains);
        }

        internal static string StartupStatus(string name, bool user)
        {
            if (!user) return "À vérifier dans Windows";
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(
                    @"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"))
                {
                    byte[] data = k == null ? null : k.GetValue(name) as byte[];
                    if (data != null && data.Length > 0 && (data[0] == 3 || data[0] == 7))
                        return "Désactivé dans Windows";
                }
            }
            catch { }
            return "Présent au démarrage";
        }

        internal static string ShortcutTarget(string path)
        {
            if (!path.EndsWith(".lnk", StringComparison.OrdinalIgnoreCase)) return path;
            object shell = null;
            object shortcut = null;
            try
            {
                Type t = Type.GetTypeFromProgID("WScript.Shell");
                if (t == null) return "";
                shell = Activator.CreateInstance(t);
                shortcut = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { path });
                return Convert.ToString(shortcut.GetType().InvokeMember("TargetPath",
                    BindingFlags.GetProperty, null, shortcut, null));
            }
            catch { return ""; }
            finally
            {
                if (shortcut != null && Marshal.IsComObject(shortcut)) Marshal.FinalReleaseComObject(shortcut);
                if (shell != null && Marshal.IsComObject(shell)) Marshal.FinalReleaseComObject(shell);
            }
        }

        internal static List<StartupEntry> GetStartup(List<string> warnings)
        {
            List<StartupEntry> entries = new List<StartupEntry>();
            ReadRun(entries, warnings, RegistryHive.CurrentUser, RegistryView.Default, "Mon compte", true);
            ReadRun(entries, warnings, RegistryHive.LocalMachine, RegistryView.Registry64, "Tous les comptes (64 bits)", false);
            if (Environment.Is64BitOperatingSystem)
                ReadRun(entries, warnings, RegistryHive.LocalMachine, RegistryView.Registry32, "Tous les comptes (32 bits)", false);
            ReadFolder(entries, warnings, Environment.GetFolderPath(Environment.SpecialFolder.Startup), "Mon dossier Démarrage", true);
            ReadFolder(entries, warnings, Environment.GetFolderPath(Environment.SpecialFolder.CommonStartup), "Démarrage tous comptes", false);
            ReadAIServices(entries, warnings);
            ReadAIScheduledTasks(entries, warnings);
            return entries.OrderByDescending(x => x.IsAI).ThenBy(x => x.Name, StringComparer.CurrentCultureIgnoreCase).ToList();
        }

        private static void ReadRun(List<StartupEntry> list, List<string> warnings, RegistryHive hive,
                                    RegistryView view, string source, bool editable)
        {
            try
            {
                using (RegistryKey root = RegistryKey.OpenBaseKey(hive, view))
                using (RegistryKey k = root.OpenSubKey(UserRun))
                {
                    if (k == null) return;
                    foreach (string name in k.GetValueNames())
                    {
                        RegistryValueKind kind;
                        object val;
                        try
                        {
                            kind = k.GetValueKind(name);
                            val = k.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames);
                        }
                        catch { continue; }
                        string command = val as string;
                        if (command == null || (kind != RegistryValueKind.String && kind != RegistryValueKind.ExpandString))
                            continue;
                        list.Add(new StartupEntry {
                            Name = String.IsNullOrEmpty(name) ? "(Sans nom)" : name, ValueName = name,
                            Source = source, Detail = command, IsUser = editable, Kind = "Registry",
                            ValueKind = kind, IsAI = IsAI(name + " " + command),
                            Protected = IsProtected(name + " " + command), Status = StartupStatus(name, editable)
                        });
                    }
                }
            }
            catch (Exception e) { warnings.Add(source + " : " + e.Message); }
        }

        private static void ReadFolder(List<StartupEntry> list, List<string> warnings, string folder, string source, bool editable)
        {
            if (String.IsNullOrEmpty(folder)) return;
            try
            {
                if (!Directory.Exists(folder)) return;
                foreach (string path in Directory.GetFiles(folder))
                {
                    string ext = Path.GetExtension(path).ToLowerInvariant();
                    if (ext != ".lnk" && ext != ".exe" && ext != ".cmd" && ext != ".bat" && ext != ".url") continue;
                    string target = ShortcutTarget(path);
                    string name = Path.GetFileNameWithoutExtension(path);
                    list.Add(new StartupEntry {
                        Name = name, Source = source, Detail = path + (String.IsNullOrEmpty(target) ? "" : " → " + target),
                        IsUser = editable, Kind = "File", Path = path, IsAI = IsAI(name + " " + target),
                        Protected = IsProtected(name + " " + target),
                        Status = "Présent dans le dossier"
                    });
                }
            }
            catch (Exception e) { warnings.Add(source + " : " + e.Message); }
        }

        private static void ReadAIServices(List<StartupEntry> list, List<string> warnings)
        {
            try
            {
                using (ManagementObjectSearcher search = new ManagementObjectSearcher(
                    "SELECT Name, DisplayName, State, StartMode, PathName FROM Win32_Service"))
                using (ManagementObjectCollection results = search.Get())
                {
                    foreach (ManagementObject service in results)
                    {
                        using (service)
                        {
                            try
                            {
                                string name = Convert.ToString(service["Name"]);
                                string display = Convert.ToString(service["DisplayName"]);
                                string path = Convert.ToString(service["PathName"]);
                                if (!IsAI(name + " " + display + " " + path)) continue;
                                string mode = Convert.ToString(service["StartMode"]);
                                string state = Convert.ToString(service["State"]);
                                string status = (mode == "Auto" ? "Démarrage automatique" :
                                    mode == "Manual" ? "Démarrage manuel" : mode == "Disabled" ? "Désactivé" : mode)
                                    + " / " + (state == "Running" ? "en cours" : state == "Stopped" ? "arrêté" : state);
                                list.Add(new StartupEntry { Name = display, Source = "Service IA possible",
                                    Status = status, Detail = path, Kind = "Service", IsUser = false,
                                    IsAI = true, Protected = IsProtected(name + " " + display + " " + path) });
                            }
                            catch { }
                        }
                    }
                }
            }
            catch { warnings.Add("Impossible d'analyser les services Windows."); }
        }

        private static void ReadAIScheduledTasks(List<StartupEntry> list, List<string> warnings)
        {
            try
            {
                Type type = Type.GetTypeFromProgID("Schedule.Service");
                if (type == null) { warnings.Add("Planificateur Windows indisponible."); return; }
                dynamic scheduler = Activator.CreateInstance(type);
                scheduler.Connect();
                dynamic root = scheduler.GetFolder("\\");
                ReadAITaskFolder(root, list, 0);
            }
            catch { warnings.Add("Impossible d'analyser les tâches planifiées."); }
        }

        internal static void ReadAITaskFolder(dynamic folder, List<StartupEntry> list, int depth)
        {
            if (depth > 12) return;
            try
            {
                foreach (dynamic task in folder.GetTasks(1))
                {
                    try
                    {
                        string name = Convert.ToString(task.Name);
                        string path = Convert.ToString(task.Path);
                        string xml = Convert.ToString(task.Xml);
                        if (!IsAI(name + " " + path + " " + xml)) continue;
                        bool enabled = Convert.ToBoolean(task.Enabled);
                        list.Add(new StartupEntry { Name = name, Source = "Tâche IA possible",
                            Status = enabled ? "Activée — déclencheur à vérifier" : "Désactivée",
                            Detail = path, Kind = "Task", IsUser = false, IsAI = true,
                            Protected = IsProtected(name + " " + path + " " + xml) });
                    }
                    catch { }
                }
            }
            catch { }
            try
            {
                foreach (dynamic child in folder.GetFolders(0)) ReadAITaskFolder(child, list, depth + 1);
            }
            catch { }
        }

        internal static Dictionary<int, string> ProcessCommands()
        {
            Dictionary<int, string> commands = new Dictionary<int, string>();
            try
            {
                using (ManagementObjectSearcher search = new ManagementObjectSearcher(
                    "SELECT ProcessId, CommandLine FROM Win32_Process"))
                using (ManagementObjectCollection results = search.Get())
                {
                    foreach (ManagementObject process in results)
                    {
                        using (process)
                        {
                            try
                            {
                                int id = Convert.ToInt32(process["ProcessId"]);
                                string command = Convert.ToString(process["CommandLine"]);
                                if (!String.IsNullOrEmpty(command)) commands[id] = command;
                            }
                            catch { }
                        }
                    }
                }
            }
            catch { }
            return commands;
        }

        private static bool EqualRaw(object a, object b)
        {
            if (a == null || b == null) return a == b;
            return Object.Equals(a, b);
        }

        internal static string DisableRegistry(StartupEntry e)
        {
            if (e == null || !e.IsUser || e.Kind != "Registry") throw new InvalidOperationException("Entrée non modifiable.");
            if (IsProtected(e.Name + " " + e.Detail)) throw new InvalidOperationException("Élément protégé.");
            using (RegistryKey source = Registry.CurrentUser.OpenSubKey(UserRun, true))
            {
                if (source == null) throw new InvalidOperationException("La liste de démarrage n'est plus accessible.");
                string name = e.ValueName;
                if (!source.GetValueNames().Any(x => String.Equals(x, name, StringComparison.OrdinalIgnoreCase)))
                    throw new InvalidOperationException("Cette entrée a déjà changé. Actualise la liste.");
                RegistryValueKind kind = source.GetValueKind(name);
                object value = source.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames);
                if ((kind != RegistryValueKind.String && kind != RegistryValueKind.ExpandString) ||
                    kind != e.ValueKind || !EqualRaw(value, e.Detail))
                    throw new InvalidOperationException("Cette entrée a changé. Actualise la liste.");
                string id = Guid.NewGuid().ToString("N");
                using (RegistryKey backup = Registry.CurrentUser.CreateSubKey(BackupRoot + "\\" + id))
                {
                    if (backup == null) throw new InvalidOperationException("Impossible de sauvegarder l'entrée.");
                    backup.SetValue("Kind", "Registry", RegistryValueKind.String);
                    backup.SetValue("Name", name, RegistryValueKind.String);
                    backup.SetValue("ValueKind", (int)kind, RegistryValueKind.DWord);
                    backup.SetValue("Raw", value, kind);
                    backup.SetValue("When", DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"), RegistryValueKind.String);
                    backup.Flush();
                    object saved = backup.GetValue("Raw", null, RegistryValueOptions.DoNotExpandEnvironmentNames);
                    if (!EqualRaw(saved, value)) throw new IOException("La sauvegarde n'a pas pu être vérifiée.");
                }
                source.DeleteValue(name, true);
                source.Flush();
                return id;
            }
        }

        internal static string DisableFile(StartupEntry e)
        {
            if (e == null || !e.IsUser || e.Kind != "File") throw new InvalidOperationException("Entrée non modifiable.");
            string userFolder = Environment.GetFolderPath(Environment.SpecialFolder.Startup);
            string original = Path.GetFullPath(e.Path);
            if (!String.Equals(Path.GetDirectoryName(original), Path.GetFullPath(userFolder).TrimEnd('\\'),
                               StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Ce raccourci n'est pas dans ton dossier Démarrage.");
            if (IsProtected(e.Name + " " + ShortcutTarget(original))) throw new InvalidOperationException("Élément protégé.");
            if (!File.Exists(original)) throw new FileNotFoundException("Ce raccourci a déjà changé.", original);
            Directory.CreateDirectory(BackupDir);
            string id = Guid.NewGuid().ToString("N");
            string saved = Path.Combine(BackupDir, id + ".desactive");
            using (RegistryKey backup = Registry.CurrentUser.CreateSubKey(BackupRoot + "\\" + id))
            {
                if (backup == null) throw new InvalidOperationException("Impossible de sauvegarder le raccourci.");
                backup.SetValue("Kind", "File", RegistryValueKind.String);
                backup.SetValue("Name", Path.GetFileName(original), RegistryValueKind.String);
                backup.SetValue("Original", original, RegistryValueKind.String);
                backup.SetValue("When", DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"), RegistryValueKind.String);
                backup.Flush();
            }
            File.Move(original, saved);
            return id;
        }

        internal static List<BackupEntry> GetBackups()
        {
            List<BackupEntry> list = new List<BackupEntry>();
            using (RegistryKey parent = Registry.CurrentUser.OpenSubKey(BackupRoot))
            {
                if (parent == null) return list;
                foreach (string id in parent.GetSubKeyNames())
                {
                    if (!Guid.TryParseExact(id, "N", out _unusedGuid)) continue;
                    using (RegistryKey b = parent.OpenSubKey(id))
                    {
                        if (b == null) continue;
                        string kind = Convert.ToString(b.GetValue("Kind", ""));
                        if (kind != "Registry" && kind != "File") continue;
                        list.Add(new BackupEntry {
                            Id = id, Kind = kind, Name = Convert.ToString(b.GetValue("Name", "(Sans nom)")),
                            When = Convert.ToString(b.GetValue("When", "")),
                            Detail = kind == "Registry" ? "Entrée du démarrage de mon compte" : Convert.ToString(b.GetValue("Original", ""))
                        });
                    }
                }
            }
            return list.OrderByDescending(x => x.When).ToList();
        }
        private static Guid _unusedGuid;

        internal static void Restore(string id)
        {
            Guid parsed;
            if (!Guid.TryParseExact(id, "N", out parsed)) throw new InvalidOperationException("Sauvegarde invalide.");
            using (RegistryKey parent = Registry.CurrentUser.OpenSubKey(BackupRoot, true))
            {
                if (parent == null) throw new InvalidOperationException("Sauvegarde introuvable.");
                using (RegistryKey b = parent.OpenSubKey(id))
                {
                    if (b == null) throw new InvalidOperationException("Sauvegarde introuvable.");
                    string kind = Convert.ToString(b.GetValue("Kind", ""));
                    if (kind == "Registry")
                    {
                        string name = Convert.ToString(b.GetValue("Name", ""));
                        object raw = b.GetValue("Raw", null, RegistryValueOptions.DoNotExpandEnvironmentNames);
                        int k = Convert.ToInt32(b.GetValue("ValueKind", 0));
                        if (raw == null || (k != (int)RegistryValueKind.String && k != (int)RegistryValueKind.ExpandString))
                            throw new InvalidOperationException("Sauvegarde incomplète ; aucune modification effectuée.");
                        using (RegistryKey source = Registry.CurrentUser.CreateSubKey(UserRun))
                        {
                            if (source.GetValueNames().Any(x => String.Equals(x, name, StringComparison.OrdinalIgnoreCase)))
                                throw new InvalidOperationException("Une entrée de ce nom existe déjà : elle n'a pas été remplacée.");
                            source.SetValue(name, raw, (RegistryValueKind)k);
                            source.Flush();
                            if (!EqualRaw(source.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames), raw))
                                throw new IOException("La restauration n'a pas pu être vérifiée.");
                        }
                    }
                    else if (kind == "File")
                    {
                        string original = Convert.ToString(b.GetValue("Original", ""));
                        string userFolder = Environment.GetFolderPath(Environment.SpecialFolder.Startup);
                        if (String.IsNullOrEmpty(original) || !String.Equals(Path.GetDirectoryName(Path.GetFullPath(original)),
                            Path.GetFullPath(userFolder).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                            throw new InvalidOperationException("Emplacement de sauvegarde invalide.");
                        string saved = Path.Combine(BackupDir, id + ".desactive");
                        if (File.Exists(original)) throw new InvalidOperationException("Un fichier de ce nom existe déjà : il n'a pas été remplacé.");
                        if (!File.Exists(saved)) throw new InvalidOperationException("Le raccourci sauvegardé est introuvable.");
                        File.Move(saved, original);
                    }
                    else throw new InvalidOperationException("Type de sauvegarde inconnu.");
                }
                parent.DeleteSubKeyTree(id);
                parent.Flush();
            }
        }
    }

    internal sealed class StartupEntry
    {
        public string Name, ValueName, Source, Detail, Status, Kind, Path;
        public bool IsAI, IsUser, Protected;
        public RegistryValueKind ValueKind;
    }
    internal sealed class BackupEntry
    {
        public string Id, Kind, Name, When, Detail;
    }
    internal sealed class ProcessEntry
    {
        public int Pid;
        public string Name, Path, Command;
        public long StartTicks, Memory;
    }

    internal sealed class MainForm : Form
    {
        private DataGridView startupGrid, processGrid, backupGrid;
        private Label status, mem;
        private readonly Color blue = Color.FromArgb(25, 55, 85);

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
        private class MemoryStatus
        {
            public uint Length = (uint)Marshal.SizeOf(typeof(MemoryStatus));
            public uint MemoryLoad;
            public ulong TotalPhys, AvailPhys, TotalPageFile, AvailPageFile, TotalVirtual, AvailVirtual, AvailExtendedVirtual;
        }
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool GlobalMemoryStatusEx([In, Out] MemoryStatus status);

        public MainForm()
        {
            Text = "Au Bon Livre — Démarrage léger";
            StartPosition = FormStartPosition.CenterScreen;
            Size = new Size(1080, 740);
            MinimumSize = new Size(850, 600);
            Font = new Font("Segoe UI", 9F);
            BackColor = Color.White;

            TableLayoutPanel layout = new TableLayoutPanel { Dock = DockStyle.Fill, RowCount = 3, ColumnCount = 1 };
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 100));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 32));
            Controls.Add(layout);

            Panel header = new Panel { Dock = DockStyle.Fill, BackColor = blue, Padding = new Padding(18, 8, 18, 4) };
            Label title = new Label { Text = "DÉMARRAGE LÉGER", ForeColor = Color.White, Font = new Font("Segoe UI", 17F, FontStyle.Bold),
                AutoSize = true, Location = new Point(18, 8) };
            Label subtitle = new Label { Text = "Repère les applications et choisis ce qui peut attendre.",
                ForeColor = Color.FromArgb(215, 230, 242), AutoSize = true, Location = new Point(20, 42) };
            mem = new Label { Text = "Mémoire : analyse en cours", ForeColor = Color.White, AutoSize = true, Location = new Point(20, 68) };
            header.Controls.Add(title); header.Controls.Add(subtitle); header.Controls.Add(mem);
            layout.Controls.Add(header, 0, 0);

            TabControl tabs = new TabControl { Dock = DockStyle.Fill, Padding = new Point(12, 6) };
            layout.Controls.Add(tabs, 0, 1);
            startupGrid = MakeGrid(new string[] { "Application", "Origine", "Statut", "Repère" });
            processGrid = MakeGrid(new string[] { "Processus", "Mémoire utilisée", "N° PID", "Repère" });
            backupGrid = MakeGrid(new string[] { "Application", "Désactivée le", "Emplacement d'origine" });
            tabs.TabPages.Add(MakeStartupTab());
            tabs.TabPages.Add(MakeProcessTab());
            tabs.TabPages.Add(MakeBackupTab());
            status = new Label { Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleLeft, Padding = new Padding(10, 0, 0, 0),
                ForeColor = Color.FromArgb(70, 80, 90), Text = "Aucun changement n'est effectué sans ton accord." };
            layout.Controls.Add(status, 0, 2);
            Shown += delegate { RefreshAll(); };
        }

        private DataGridView MakeGrid(string[] columns)
        {
            DataGridView g = new DataGridView();
            g.Dock = DockStyle.Fill; g.ReadOnly = true; g.MultiSelect = false;
            g.SelectionMode = DataGridViewSelectionMode.FullRowSelect;
            g.AllowUserToAddRows = false; g.AllowUserToDeleteRows = false;
            g.AllowUserToResizeRows = false; g.RowHeadersVisible = false;
            g.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill;
            g.BackgroundColor = Color.White; g.BorderStyle = BorderStyle.None;
            g.ColumnHeadersHeightSizeMode = DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            g.DefaultCellStyle.SelectionBackColor = Color.FromArgb(40, 100, 145);
            foreach (string c in columns) g.Columns.Add(c, c);
            return g;
        }
        private TabPage MakeTab(string title, string info, DataGridView grid, params Control[] buttons)
        {
            TabPage tab = new TabPage(title) { BackColor = Color.White };
            TableLayoutPanel t = new TableLayoutPanel { Dock = DockStyle.Fill, RowCount = 3, ColumnCount = 1, Padding = new Padding(8) };
            t.RowStyles.Add(new RowStyle(SizeType.Absolute, 70));
            t.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            t.RowStyles.Add(new RowStyle(SizeType.Absolute, 58));
            Label note = new Label { Text = info, Dock = DockStyle.Fill, Padding = new Padding(3), AutoEllipsis = true };
            FlowLayoutPanel bar = new FlowLayoutPanel { Dock = DockStyle.Fill, WrapContents = false, Padding = new Padding(0, 8, 0, 0) };
            foreach (Control b in buttons) bar.Controls.Add(b);
            t.Controls.Add(note, 0, 0); t.Controls.Add(grid, 0, 1); t.Controls.Add(bar, 0, 2);
            tab.Controls.Add(t); return tab;
        }
        private Button Button(string text, EventHandler handler)
        {
            Button b = new Button { Text = text, AutoSize = true, Height = 36, Padding = new Padding(9, 0, 9, 0),
                BackColor = Color.FromArgb(232, 241, 247), FlatStyle = FlatStyle.Flat, Margin = new Padding(0, 0, 8, 0) };
            b.FlatAppearance.BorderColor = Color.FromArgb(190, 210, 224); b.Click += handler; return b;
        }
        private TabPage MakeStartupTab()
        {
            string info = "Sélectionne une ligne puis désactive-la si tu n'en as pas besoin au démarrage. « IA possible » est un indice à vérifier, pas une certitude.\n" +
                "Ton démarrage classique est modifiable. Services et tâches IA possibles : lecture seule. Certaines applis Windows ne sont pas listées.";
            return MakeTab("1. Au démarrage", info, startupGrid,
                Button("Désactiver la sélection", DisableClicked),
                Button("Actualiser", delegate { RefreshAll(); }),
                Button("Démarrage Windows", delegate { OpenWindowsStartup(); }),
                Button("Tâches Windows", delegate { TryStart("taskschd.msc"); }),
                Button("Exporter un rapport", ExportClicked));
        }
        private TabPage MakeProcessTab()
        {
            string info = "Mémoire utilisée actuellement par chaque processus. Une application peut apparaître plusieurs fois.\n" +
                "Arrêter un processus peut fermer ton travail ; la désactivation au démarrage est une action différente.";
            return MakeTab("2. En mémoire", info, processGrid,
                Button("Arrêter la sélection", StopClicked),
                Button("Actualiser", delegate { RefreshAll(); }),
                Button("Gestionnaire des tâches", delegate { TryStart("taskmgr.exe"); }));
        }
        private TabPage MakeBackupTab()
        {
            string info = "Les éléments désactivés avec cet outil sont conservés ici. Sélectionne une ligne pour la remettre au démarrage.\n" +
                "La restauration ne remplace jamais une entrée qui existe déjà.";
            return MakeTab("3. Restaurer", info, backupGrid,
                Button("Restaurer la sélection", RestoreClicked),
                Button("Actualiser", delegate { RefreshAll(); }));
        }

        private void RefreshAll()
        {
            Cursor = Cursors.WaitCursor;
            try
            {
                MemoryStatus m = new MemoryStatus();
                if (GlobalMemoryStatusEx(m))
                {
                    double total = m.TotalPhys / 1073741824.0;
                    double used = (m.TotalPhys - m.AvailPhys) / 1073741824.0;
                    mem.Text = String.Format("Mémoire vive : {0:F1} Go utilisés sur {1:F1} Go ({2} %)", used, total, m.MemoryLoad);
                }
                List<string> warnings = new List<string>();
                startupGrid.Rows.Clear();
                foreach (StartupEntry e in Program.GetStartup(warnings))
                {
                    string clue = e.Protected ? "Protégé" : e.IsAI ? "IA possible — à vérifier" : e.IsUser ? "À examiner" : "Voir dans Windows";
                    int i = startupGrid.Rows.Add(e.Name, e.Source, e.Status, clue);
                    startupGrid.Rows[i].Tag = e;
                    if (e.IsAI && !e.Protected) startupGrid.Rows[i].DefaultCellStyle.BackColor = Color.FromArgb(255, 249, 218);
                    startupGrid.Rows[i].Cells[0].ToolTipText = e.Detail;
                }
                backupGrid.Rows.Clear();
                foreach (BackupEntry b in Program.GetBackups())
                {
                    int i = backupGrid.Rows.Add(b.Name, b.When, b.Detail);
                    backupGrid.Rows[i].Tag = b;
                }
                List<ProcessEntry> procs = new List<ProcessEntry>();
                Dictionary<int, string> commands = Program.ProcessCommands();
                foreach (Process p in Process.GetProcesses())
                {
                    try
                    {
                        ProcessEntry e = new ProcessEntry { Pid = p.Id, Name = p.ProcessName, Memory = p.WorkingSet64 };
                        try { e.StartTicks = p.StartTime.ToUniversalTime().Ticks; } catch { e.StartTicks = 0; }
                        try { e.Path = p.MainModule.FileName; } catch { e.Path = ""; }
                        string command; e.Command = commands.TryGetValue(e.Pid, out command) ? command : "";
                        procs.Add(e);
                    }
                    catch { }
                    finally { p.Dispose(); }
                }
                processGrid.Rows.Clear();
                foreach (ProcessEntry e in procs.OrderByDescending(x => x.Memory))
                {
                    string clue = Program.IsProtected(e.Name + " " + e.Path + " " + e.Command) ? "Protégé" :
                        Program.IsAI(e.Name + " " + e.Path + " " + e.Command) ? "IA possible — à vérifier" : "À examiner";
                    int i = processGrid.Rows.Add(e.Name, String.Format("{0:F0} Mo", e.Memory / 1048576.0), e.Pid.ToString(), clue);
                    processGrid.Rows[i].Tag = e; processGrid.Rows[i].Cells[0].ToolTipText = String.IsNullOrEmpty(e.Command) ? e.Path : e.Command;
                    if (Program.IsAI(e.Name + " " + e.Path + " " + e.Command) && !Program.IsProtected(e.Name + " " + e.Path + " " + e.Command))
                        processGrid.Rows[i].DefaultCellStyle.BackColor = Color.FromArgb(255, 249, 218);
                }
                startupGrid.ClearSelection(); processGrid.ClearSelection(); backupGrid.ClearSelection();
                status.Text = warnings.Count == 0 ? "Analyse terminée. Aucun changement automatique." :
                    "Analyse partielle : certains emplacements n'ont pas pu être lus.";
                if (warnings.Count > 0) status.Tag = String.Join("\n", warnings.ToArray());
            }
            catch (Exception e) { MessageBox.Show(this, e.Message, "Analyse incomplète", MessageBoxButtons.OK, MessageBoxIcon.Warning); }
            finally { Cursor = Cursors.Default; }
        }
        private T Selected<T>(DataGridView grid) where T : class
        {
            if (grid.SelectedRows.Count != 1) return null;
            return grid.SelectedRows[0].Tag as T;
        }
        private void DisableClicked(object sender, EventArgs args)
        {
            StartupEntry e = Selected<StartupEntry>(startupGrid);
            if (e == null) { MessageBox.Show(this, "Clique d'abord sur l'application à désactiver."); return; }
            if (!e.IsUser)
            {
                MessageBox.Show(this, "Cette entrée est affichée pour information. Elle ne peut pas être modifiée par ce programme. Pour une tâche, utilise le bouton Tâches Windows. Tu peux aussi me demander conseil avant de modifier quoi que ce soit.", "Lecture seule");
                return;
            }
            if (e.Protected)
            {
                MessageBox.Show(this, "Cet élément est protégé par précaution. Il ne sera pas modifié.", "Élément protégé");
                return;
            }
            if (e.Status == "Désactivé dans Windows")
            {
                MessageBox.Show(this, "Windows a déjà désactivé cet élément au démarrage.", "Déjà désactivé");
                return;
            }
            string message = "Désactiver « " + e.Name + " » au démarrage de TON compte ?\n\n" +
                "Le logiciel reste installé et tu pourras le relancer toi-même. Tu pourras aussi le remettre via l'onglet Restaurer.\n\n" +
                "Emplacement : " + e.Source + "\nCommande / fichier : " + e.Detail;
            if (MessageBox.Show(this, message, "Confirmer la désactivation", MessageBoxButtons.YesNo,
                MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            try
            {
                if (e.Kind == "Registry") Program.DisableRegistry(e); else Program.DisableFile(e);
                RefreshAll(); status.Text = "Désactivé au démarrage : " + e.Name + ". Tu peux le restaurer.";
            }
            catch (Exception ex) { MessageBox.Show(this, ex.Message, "Impossible de désactiver", MessageBoxButtons.OK, MessageBoxIcon.Warning); RefreshAll(); }
        }
        private void RestoreClicked(object sender, EventArgs args)
        {
            BackupEntry e = Selected<BackupEntry>(backupGrid);
            if (e == null) { MessageBox.Show(this, "Clique d'abord sur l'élément à restaurer."); return; }
            if (MessageBox.Show(this, "Remettre « " + e.Name + " » au démarrage de ton compte ?", "Confirmer la restauration",
                MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            try { Program.Restore(e.Id); RefreshAll(); status.Text = "Restauré : " + e.Name + "."; }
            catch (Exception ex) { MessageBox.Show(this, ex.Message, "Restauration impossible", MessageBoxButtons.OK, MessageBoxIcon.Warning); RefreshAll(); }
        }
        private void StopClicked(object sender, EventArgs args)
        {
            ProcessEntry e = Selected<ProcessEntry>(processGrid);
            if (e == null) { MessageBox.Show(this, "Clique d'abord sur un processus."); return; }
            if (e.Pid == Process.GetCurrentProcess().Id || e.StartTicks == 0 || String.IsNullOrEmpty(e.Path) ||
                Program.IsProtected(e.Name + " " + e.Path + " " + e.Command))
            {
                MessageBox.Show(this, "Ce processus est protégé ou son identité ne peut pas être vérifiée. Il ne sera pas arrêté.", "Action bloquée");
                return;
            }
            string message = "Arrêter maintenant « " + e.Name + " » (PID " + e.Pid + ") ?\n\n" +
                "Les travaux non enregistrés de ce processus peuvent être perdus. Il peut aussi être relancé par un service.\n\nFichier : " + e.Path;
            if (MessageBox.Show(this, message, "Confirmer l'arrêt", MessageBoxButtons.YesNo,
                MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            try
            {
                using (Process p = Process.GetProcessById(e.Pid))
                {
                    if (p.StartTime.ToUniversalTime().Ticks != e.StartTicks ||
                        !String.Equals(p.MainModule.FileName, e.Path, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidOperationException("Le processus a changé. Actualise avant de réessayer.");
                    p.Kill();
                    p.WaitForExit(3000);
                }
                RefreshAll(); status.Text = "Arrêt demandé pour : " + e.Name + ".";
            }
            catch (Exception ex) { MessageBox.Show(this, ex.Message, "Arrêt impossible", MessageBoxButtons.OK, MessageBoxIcon.Warning); RefreshAll(); }
        }
        private static string CleanLine(string value)
        {
            return (value ?? "").Replace('\r', ' ').Replace('\n', ' ');
        }
        private void ExportClicked(object sender, EventArgs args)
        {
            using (SaveFileDialog dialog = new SaveFileDialog())
            {
                dialog.Title = "Enregistrer le rapport";
                dialog.Filter = "Fichier texte (*.txt)|*.txt";
                dialog.FileName = "Rapport_Demarrage_Au_Bon_Livre.txt";
                dialog.InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                if (dialog.ShowDialog(this) != DialogResult.OK) return;
                try
                {
                    StringBuilder b = new StringBuilder();
                    b.AppendLine("RAPPORT DÉMARRAGE — AU BON LIVRE");
                    b.AppendLine("Date : " + DateTime.Now.ToString("yyyy-MM-dd HH:mm"));
                    b.AppendLine(mem.Text);
                    b.AppendLine("Analyse locale ; aucune modification automatique.");
                    b.AppendLine("Les chemins et lignes de commande ne figurent pas dans ce rapport.");
                    b.AppendLine();
                    b.AppendLine("APPLICATIONS AU DÉMARRAGE ET SERVICES / TÂCHES IA POSSIBLES");
                    foreach (DataGridViewRow row in startupGrid.Rows)
                    {
                        StartupEntry e = row.Tag as StartupEntry;
                        if (e == null) continue;
                        b.AppendLine(CleanLine(e.Name) + " | " + CleanLine(e.Source) + " | " +
                            CleanLine(e.Status) + " | " + (e.Protected ? "Protégé" : e.IsAI ? "IA possible" : "À examiner"));
                    }
                    b.AppendLine();
                    b.AppendLine("PROCESSUS EN COURS (80 PREMIERS PAR MÉMOIRE)");
                    int count = 0;
                    foreach (DataGridViewRow row in processGrid.Rows)
                    {
                        ProcessEntry e = row.Tag as ProcessEntry;
                        if (e == null) continue;
                        b.AppendLine(CleanLine(e.Name) + " | " + String.Format("{0:F0} Mo", e.Memory / 1048576.0) +
                            " | PID " + e.Pid + " | " + (Program.IsProtected(e.Name + " " + e.Path + " " + e.Command)
                            ? "Protégé" : Program.IsAI(e.Name + " " + e.Path + " " + e.Command) ? "IA possible" : "À examiner"));
                        if (++count >= 80) break;
                    }
                    b.AppendLine();
                    b.AppendLine("Limites : seules les tâches et services correspondant aux noms d'IA recherchés sont listés. Certaines applications Windows sont absentes. L'indice IA est à vérifier.");
                    File.WriteAllText(dialog.FileName, b.ToString(), new UTF8Encoding(true));
                    MessageBox.Show(this, "Rapport enregistré. Tu peux l'envoyer pour demander quels éléments examiner.", "Rapport prêt");
                }
                catch (Exception ex) { MessageBox.Show(this, ex.Message, "Enregistrement impossible", MessageBoxButtons.OK, MessageBoxIcon.Warning); }
            }
        }
        private void OpenWindowsStartup()
        {
            try { Process.Start(new ProcessStartInfo("ms-settings:startupapps") { UseShellExecute = true }); }
            catch { MessageBox.Show(this, "Ouvre le Gestionnaire des tâches, puis l'onglet Applications de démarrage."); TryStart("taskmgr.exe"); }
        }
        private void TryStart(string command)
        {
            try { Process.Start(new ProcessStartInfo(command) { UseShellExecute = true }); }
            catch (Exception ex) { MessageBox.Show(this, ex.Message, "Ouverture impossible"); }
        }
    }

    internal sealed class TestTask
    {
        public string Name { get { return "Nova test"; } }
        public string Path { get { return @"\ABL-tests\Nova test"; } }
        public string Xml { get { return "<Task><Command>nova.exe</Command></Task>"; } }
        public bool Enabled { get { return true; } }
    }
    internal sealed class TestTaskFolder
    {
        public object[] GetTasks(int flags) { return new object[] { new TestTask() }; }
        public object[] GetFolders(int flags) { return new object[0]; }
    }

    internal static class SelfTest
    {
        private static void Assert(bool value, string message) { if (!value) throw new Exception("Test échoué : " + message); }
        public static void Run()
        {
            string name = "ABL_test_" + Guid.NewGuid().ToString("N");
            string raw = @"%TEMP%\fictif_AuBonLivre.exe";
            string id1 = null, id2 = null, id3 = null;
            string startupFolder = Environment.GetFolderPath(Environment.SpecialFolder.Startup);
            Directory.CreateDirectory(startupFolder);
            string shortcut = Path.Combine(startupFolder, name + ".lnk");
            try
            {
                using (MainForm form = new MainForm()) Assert(form.Controls.Count > 0, "création de l’interface");
                Assert(Program.ProcessCommands() != null, "lecture des processus");
                Assert(Program.IsAI("Ollama serveur"), "repérage IA");
                Assert(Program.IsAI("nova.exe"), "repérage Nova");
                Assert(Program.IsAI("llama-server.exe"), "repérage du moteur Nova");
                List<StartupEntry> fakeTasks = new List<StartupEntry>();
                Program.ReadAITaskFolder(new TestTaskFolder(), fakeTasks, 0);
                Assert(fakeTasks.Any(x => x.Kind == "Task" && x.Name == "Nova test"), "repérage des tâches planifiées");
                Assert(Program.IsProtected(@"C:\Windows\System32\cmd.exe"), "protection Windows");
                Assert(Program.IsProtected("SecurityHealth"), "protection sécurité");
                using (RegistryKey k = Registry.CurrentUser.CreateSubKey(Program.UserRun))
                    k.SetValue(name, raw, RegistryValueKind.ExpandString);
                StartupEntry e = new StartupEntry { Name = name, ValueName = name, Detail = raw, Kind = "Registry",
                    IsUser = true, ValueKind = RegistryValueKind.ExpandString };
                List<string> warnings = new List<string>();
                Assert(Program.GetStartup(warnings).Any(x => x.Kind == "Registry" && x.ValueName == name), "analyse du démarrage");
                id1 = Program.DisableRegistry(e);
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.UserRun))
                    Assert(!k.GetValueNames().Contains(name), "désactivation du registre");
                Assert(Program.GetBackups().Any(x => x.Id == id1), "sauvegarde présente");
                Program.Restore(id1); id1 = null;
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.UserRun))
                {
                    Assert((string)k.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames) == raw, "valeur brute restaurée");
                    Assert(k.GetValueKind(name) == RegistryValueKind.ExpandString, "type de valeur restauré");
                }
                id2 = Program.DisableRegistry(e);
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.UserRun, true))
                    k.SetValue(name, "une autre valeur", RegistryValueKind.String);
                bool conflict = false;
                try { Program.Restore(id2); } catch (InvalidOperationException) { conflict = true; }
                Assert(conflict, "refus d'écraser une valeur existante");
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.UserRun, true))
                {
                    Assert((string)k.GetValue(name) == "une autre valeur", "valeur existante préservée");
                    k.DeleteValue(name);
                }
                Program.Restore(id2); id2 = null;
                File.WriteAllText(shortcut, "test réversible");
                StartupEntry f = new StartupEntry { Name = name, Path = shortcut, Kind = "File", IsUser = true };
                id3 = Program.DisableFile(f);
                Assert(!File.Exists(shortcut), "désactivation du fichier");
                Program.Restore(id3); id3 = null;
                Assert(File.ReadAllText(shortcut) == "test réversible", "raccourci restauré");
            }
            finally
            {
                try { using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.UserRun, true)) if (k != null) k.DeleteValue(name, false); } catch { }
                try { if (File.Exists(shortcut)) File.Delete(shortcut); } catch { }
                foreach (string id in new string[] { id1, id2, id3 })
                {
                    if (id == null) continue;
                    try { using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.BackupRoot, true)) if (k != null) k.DeleteSubKeyTree(id, false); } catch { }
                    try { string p = Path.Combine(Program.BackupDir, id + ".desactive"); if (File.Exists(p)) File.Delete(p); } catch { }
                }
            }
        }
    }
}