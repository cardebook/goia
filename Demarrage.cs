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
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Windows.Forms;
using System.Xml;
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
            if (args.Length >= 2 && args[0] == "--same-user")
            {
                string sid = WindowsIdentity.GetCurrent().User.Value;
                if (!String.Equals(sid, args[1], StringComparison.OrdinalIgnoreCase))
                {
                    MessageBox.Show("Le compte administrateur choisi est différent du compte de départ. " +
                        "L'outil s'arrête pour conserver les bonnes sauvegardes. Utilise un administrateur sur cette session.",
                        "Compte différent", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return 3;
                }
            }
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
            ReadServices(entries, warnings);
            ReadScheduledTasks(entries, warnings);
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
                            ValueKind = kind, View = view, IsAI = IsAI(name + " " + command),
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
                        IsUser = editable, Kind = "File", Path = path, FileSize = new FileInfo(path).Length,
                        FileTicks = File.GetLastWriteTimeUtc(path).Ticks, IsAI = IsAI(name + " " + target),
                        Protected = IsProtected(name + " " + target),
                        Status = "Présent dans le dossier"
                    });
                }
            }
            catch (Exception e) { warnings.Add(source + " : " + e.Message); }
        }

        private static void ReadServices(List<StartupEntry> list, List<string> warnings)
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
                                string id = Convert.ToString(service["Name"]);
                                string display = Convert.ToString(service["DisplayName"]);
                                string path = Convert.ToString(service["PathName"]);
                                string mode = Convert.ToString(service["StartMode"]);
                                string state = Convert.ToString(service["State"]);
                                bool ai = IsAI(id + " " + display + " " + path);
                                if (mode != "Auto" && !ai) continue;
                                string stat = (mode == "Auto" ? "Démarrage automatique" :
                                    mode == "Manual" ? "Démarrage manuel" : mode == "Disabled" ? "Désactivé" : mode)
                                    + " / " + (state == "Running" ? "en cours" : state == "Stopped" ? "arrêté" : state);
                                list.Add(new StartupEntry { Name = display, Source = "Service Windows",
                                    Status = stat, Detail = path, ServiceId = id, Mode = mode, Kind = "Service",
                                    IsUser = false, IsAI = ai, Protected = IsProtected(id + " " + display + " " + path) });
                            }
                            catch { }
                        }
                    }
                }
            }
            catch { warnings.Add("Impossible d'analyser les services Windows."); }
        }

        private static void ReadScheduledTasks(List<StartupEntry> list, List<string> warnings)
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

        private static XmlDocument LoadTaskXml(string xml)
        {
            XmlReaderSettings settings = new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null };
            XmlDocument document = new XmlDocument { XmlResolver = null, PreserveWhitespace = false };
            using (StringReader reader = new StringReader(xml))
            using (XmlReader parser = XmlReader.Create(reader, settings)) document.Load(parser);
            return document;
        }

        internal static bool IsStartupTask(string xml)
        {
            try
            {
                XmlDocument doc = LoadTaskXml(xml);
                return doc.SelectSingleNode("//*[local-name()='Triggers']/*[local-name()='BootTrigger' or local-name()='LogonTrigger']") != null;
            }
            catch { return false; }
        }

        internal static string TaskSignature(string xml)
        {
            XmlDocument doc = LoadTaskXml(xml);
            XmlNode enabled = doc.SelectSingleNode("/*[local-name()='Task']/*[local-name()='Settings']/*[local-name()='Enabled']");
            if (enabled != null) enabled.ParentNode.RemoveChild(enabled);
            using (SHA256 h = SHA256.Create())
                return BitConverter.ToString(h.ComputeHash(Encoding.UTF8.GetBytes(doc.OuterXml))).Replace("-", "");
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
                        bool ai = IsAI(name + " " + path + " " + xml);
                        bool startup = IsStartupTask(xml);
                        if (!ai && !startup) continue;
                        bool enabled = Convert.ToBoolean(task.Enabled);
                        list.Add(new StartupEntry { Name = name, Source = "Tâche planifiée",
                            Status = enabled ? (startup ? "Activée — démarrage ou connexion" : "Activée — autre déclencheur") : "Désactivée",
                            Detail = path, Path = path, Kind = "Task", IsUser = false, IsAI = ai,
                            Signature = TaskSignature(xml),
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

        internal static RegistryKey RegistryBase(bool user, RegistryView view)
        {
            return RegistryKey.OpenBaseKey(user ? RegistryHive.CurrentUser : RegistryHive.LocalMachine,
                user ? RegistryView.Default : view);
        }

        private static void DropBackup(string id)
        {
            using (RegistryKey p = Registry.CurrentUser.OpenSubKey(BackupRoot, true))
                if (p != null) p.DeleteSubKeyTree(id, false);
        }

        private static RegistryKey BeginBackup(string id, string kind, string name, bool admin)
        {
            RegistryKey b = Registry.CurrentUser.CreateSubKey(BackupRoot + "\\" + id);
            if (b == null) throw new InvalidOperationException("Impossible de sauvegarder cet élément.");
            b.SetValue("Kind", kind, RegistryValueKind.String);
            b.SetValue("Name", name ?? "", RegistryValueKind.String);
            b.SetValue("Admin", admin ? 1 : 0, RegistryValueKind.DWord);
            b.SetValue("When", DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"), RegistryValueKind.String);
            return b;
        }

        internal static string DisableRegistry(StartupEntry e)
        {
            if (e == null || e.Kind != "Registry") throw new InvalidOperationException("Entrée non modifiable.");
            using (RegistryKey root = RegistryBase(e.IsUser, e.View))
            using (RegistryKey source = root.OpenSubKey(UserRun, true))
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
                using (RegistryKey backup = BeginBackup(id, "Registry", name, !e.IsUser))
                {
                    backup.SetValue("Hive", e.IsUser ? "CurrentUser" : "LocalMachine");
                    backup.SetValue("View", (int)(e.IsUser ? RegistryView.Default : e.View), RegistryValueKind.DWord);
                    backup.SetValue("ValueKind", (int)kind, RegistryValueKind.DWord);
                    backup.SetValue("Raw", value, kind);
                    backup.Flush();
                    if (!EqualRaw(backup.GetValue("Raw", null, RegistryValueOptions.DoNotExpandEnvironmentNames), value))
                        throw new IOException("La sauvegarde n'a pas pu être vérifiée.");
                }
                try
                {
                    source.DeleteValue(name, true);
                    source.Flush();
                    return id;
                }
                catch
                {
                    try {
                        if (source.GetValueNames().Any(x => String.Equals(x, name, StringComparison.OrdinalIgnoreCase)) &&
                            EqualRaw(source.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames), value))
                            DropBackup(id);
                    } catch { }
                    throw;
                }
            }
        }

        private static bool IsStartupFolder(string original, bool user)
        {
            string folder = Environment.GetFolderPath(user ? Environment.SpecialFolder.Startup : Environment.SpecialFolder.CommonStartup);
            if (String.IsNullOrEmpty(folder) || String.IsNullOrEmpty(original)) return false;
            return String.Equals(Path.GetDirectoryName(Path.GetFullPath(original)),
                Path.GetFullPath(folder).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase);
        }

        private static string FileSignature(string path)
        {
            using (SHA256 h = SHA256.Create())
            using (FileStream f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
                return BitConverter.ToString(h.ComputeHash(f)).Replace("-", "");
        }

        internal static string DisableFile(StartupEntry e)
        {
            if (e == null || e.Kind != "File") throw new InvalidOperationException("Entrée non modifiable.");
            string original = Path.GetFullPath(e.Path);
            if (!IsStartupFolder(original, e.IsUser))
                throw new InvalidOperationException("Ce fichier n'est plus dans le dossier Démarrage indiqué.");
            FileInfo info = new FileInfo(original);
            if (!info.Exists) throw new FileNotFoundException("Ce fichier a déjà changé.", original);
            if (e.FileTicks != 0 && (e.FileTicks != info.LastWriteTimeUtc.Ticks || e.FileSize != info.Length))
                throw new InvalidOperationException("Ce fichier a changé. Actualise la liste.");
            string hash = FileSignature(original);
            Directory.CreateDirectory(BackupDir);
            string id = Guid.NewGuid().ToString("N");
            string saved = Path.Combine(BackupDir, id + ".desactive");
            using (RegistryKey backup = BeginBackup(id, "File", Path.GetFileName(original), !e.IsUser))
            {
                backup.SetValue("Original", original, RegistryValueKind.String);
                backup.SetValue("Scope", e.IsUser ? "User" : "Common", RegistryValueKind.String);
                backup.SetValue("FileHash", hash, RegistryValueKind.String);
                backup.Flush();
            }
            try { File.Move(original, saved); return id; }
            catch
            {
                try { if (File.Exists(original) && !File.Exists(saved)) DropBackup(id); } catch { }
                throw;
            }
        }

        internal static ManagementObject OpenService(string name)
        {
            if (String.IsNullOrEmpty(name) || name.IndexOf('\\') >= 0 || name.IndexOf('/') >= 0)
                throw new InvalidOperationException("Nom de service invalide.");
            string escaped = name.Replace("\\", "\\\\").Replace("'", "\\'");
            ManagementObject service = new ManagementObject(@"root\cimv2:Win32_Service.Name='" + escaped + "'");
            service.Get();
            return service;
        }

        [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr OpenSCManager(string machine, string database, uint access);
        [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr OpenService(IntPtr manager, string name, uint access);
        [DllImport("advapi32.dll", SetLastError = true)]
        private static extern bool CloseServiceHandle(IntPtr handle);
        [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool QueryServiceConfig2(IntPtr service, uint level, IntPtr buffer, uint size, out uint needed);
        [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool ChangeServiceConfig2(IntPtr service, uint level, ref int data);

        internal static int ServiceDelayedFlag(string name)
        {
            IntPtr manager = OpenSCManager(null, null, 0x0001);
            if (manager == IntPtr.Zero) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            IntPtr svc = IntPtr.Zero;
            IntPtr buffer = IntPtr.Zero;
            try
            {
                svc = OpenService(manager, name, 0x0001);
                if (svc == IntPtr.Zero) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                buffer = Marshal.AllocHGlobal(4);
                uint needed;
                if (!QueryServiceConfig2(svc, 3, buffer, 4, out needed))
                    throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                return Marshal.ReadInt32(buffer) != 0 ? 1 : 0;
            }
            finally
            {
                if (buffer != IntPtr.Zero) Marshal.FreeHGlobal(buffer);
                if (svc != IntPtr.Zero) CloseServiceHandle(svc);
                CloseServiceHandle(manager);
            }
        }

        internal static void SetServiceDelayedFlag(string name, int flag)
        {
            IntPtr manager = OpenSCManager(null, null, 0x0001);
            if (manager == IntPtr.Zero) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            IntPtr svc = IntPtr.Zero;
            try
            {
                svc = OpenService(manager, name, 0x0002);
                if (svc == IntPtr.Zero) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                if (!ChangeServiceConfig2(svc, 3, ref flag))
                    throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            }
            finally
            {
                if (svc != IntPtr.Zero) CloseServiceHandle(svc);
                CloseServiceHandle(manager);
            }
        }

        private static void SetServiceMode(ManagementObject service, string mode)
        {
            object result = service.InvokeMethod("ChangeStartMode", new object[] { mode });
            uint code = Convert.ToUInt32(result);
            if (code != 0) throw new InvalidOperationException("Windows a refusé la modification du service (code " + code + ").");
        }

        internal static string DisableService(StartupEntry e)
        {
            if (e == null || e.Kind != "Service") throw new InvalidOperationException("Service invalide.");
            using (ManagementObject service = OpenService(e.ServiceId))
            {
                string mode = Convert.ToString(service["StartMode"]);
                string path = Convert.ToString(service["PathName"]);
                if ((mode != "Auto" && mode != "Manual") || mode != e.Mode || path != e.Detail)
                    throw new InvalidOperationException("Le service a changé ou est déjà désactivé. Actualise la liste.");
                int delayed = ServiceDelayedFlag(e.ServiceId);
                string id = Guid.NewGuid().ToString("N");
                using (RegistryKey b = BeginBackup(id, "Service", e.Name, true))
                {
                    b.SetValue("ServiceId", e.ServiceId);
                    b.SetValue("OriginalMode", mode);
                    b.SetValue("ServicePath", path);
                    b.SetValue("DelayedBefore", delayed, RegistryValueKind.DWord);
                    b.SetValue("DelayedAfter", delayed, RegistryValueKind.DWord);
                    b.Flush();
                }
                try
                {
                    SetServiceMode(service, "Disabled");
                    service.Get();
                    if (Convert.ToString(service["StartMode"]) != "Disabled")
                        throw new InvalidOperationException("Le changement de mode n'a pas pu être vérifié.");
                    int after = ServiceDelayedFlag(e.ServiceId);
                    using (RegistryKey b = Registry.CurrentUser.OpenSubKey(BackupRoot + "\\" + id, true))
                    { b.SetValue("DelayedAfter", after, RegistryValueKind.DWord); b.Flush(); }
                    return id;
                }
                catch
                {
                    try { service.Get(); if (Convert.ToString(service["StartMode"]) == mode) DropBackup(id); } catch { }
                    throw;
                }
            }
        }

        internal static dynamic OpenTask(string path)
        {
            if (String.IsNullOrEmpty(path) || !path.StartsWith("\\") || path.LastIndexOf('\\') < 0)
                throw new InvalidOperationException("Chemin de tâche invalide.");
            int cut = path.LastIndexOf('\\');
            string folderName = cut == 0 ? "\\" : path.Substring(0, cut);
            string taskName = path.Substring(cut + 1);
            if (String.IsNullOrEmpty(taskName)) throw new InvalidOperationException("Nom de tâche invalide.");
            Type type = Type.GetTypeFromProgID("Schedule.Service");
            if (type == null) throw new InvalidOperationException("Planificateur Windows indisponible.");
            dynamic scheduler = Activator.CreateInstance(type);
            scheduler.Connect();
            dynamic folder = scheduler.GetFolder(folderName);
            return folder.GetTask(taskName);
        }

        internal static string DisableTask(StartupEntry e)
        {
            if (e == null || e.Kind != "Task") throw new InvalidOperationException("Tâche invalide.");
            dynamic task = OpenTask(e.Path);
            if (!Convert.ToBoolean(task.Enabled)) throw new InvalidOperationException("Cette tâche est déjà désactivée.");
            string signature = TaskSignature(Convert.ToString(task.Xml));
            if (signature != e.Signature) throw new InvalidOperationException("La tâche a changé. Actualise la liste.");
            string id = Guid.NewGuid().ToString("N");
            using (RegistryKey b = BeginBackup(id, "Task", e.Name, true))
            {
                b.SetValue("TaskPath", e.Path);
                b.SetValue("Signature", signature);
                b.Flush();
            }
            try
            {
                task.Enabled = false;
                if (Convert.ToBoolean(task.Enabled))
                    throw new InvalidOperationException("La désactivation de la tâche n'a pas pu être vérifiée.");
                if (TaskSignature(Convert.ToString(task.Xml)) != signature)
                    throw new InvalidOperationException("La tâche a changé pendant l'opération : la sauvegarde est conservée.");
                return id;
            }
            catch
            {
                try { if (Convert.ToBoolean(task.Enabled)) DropBackup(id); } catch { }
                throw;
            }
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
                        if (kind != "Registry" && kind != "File" && kind != "Service" && kind != "Task") continue;
                        string detail = kind == "Registry" ? "Entrée du démarrage Windows" :
                            kind == "File" ? Convert.ToString(b.GetValue("Original", "")) :
                            kind == "Task" ? Convert.ToString(b.GetValue("TaskPath", "")) :
                            Convert.ToString(b.GetValue("ServiceId", ""));
                        list.Add(new BackupEntry {
                            Id = id, Kind = kind, Name = Convert.ToString(b.GetValue("Name", "(Sans nom)")),
                            When = Convert.ToString(b.GetValue("When", "")), Detail = detail,
                            RequiresAdmin = Convert.ToInt32(b.GetValue("Admin", 0)) == 1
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
                    if (kind == "Registry") RestoreRegistry(b);
                    else if (kind == "File") RestoreFile(id, b);
                    else if (kind == "Task") RestoreTask(b);
                    else if (kind == "Service") RestoreService(b);
                    else throw new InvalidOperationException("Type de sauvegarde inconnu.");
                }
                parent.DeleteSubKeyTree(id);
                parent.Flush();
            }
        }

        private static void RestoreRegistry(RegistryKey b)
        {
            string name = Convert.ToString(b.GetValue("Name", ""));
            object raw = b.GetValue("Raw", null, RegistryValueOptions.DoNotExpandEnvironmentNames);
            int k = Convert.ToInt32(b.GetValue("ValueKind", 0));
            string hive = Convert.ToString(b.GetValue("Hive", "CurrentUser"));
            int viewValue = Convert.ToInt32(b.GetValue("View", (int)RegistryView.Default));
            if (hive != "CurrentUser" && hive != "LocalMachine") throw new InvalidOperationException("Emplacement de sauvegarde invalide.");
            if (viewValue != (int)RegistryView.Default && viewValue != (int)RegistryView.Registry32 && viewValue != (int)RegistryView.Registry64)
                throw new InvalidOperationException("Vue du registre invalide.");
            if (raw == null || (k != (int)RegistryValueKind.String && k != (int)RegistryValueKind.ExpandString))
                throw new InvalidOperationException("Sauvegarde incomplète ; aucune modification effectuée.");
            using (RegistryKey root = RegistryBase(hive == "CurrentUser", (RegistryView)viewValue))
            using (RegistryKey source = root.CreateSubKey(UserRun))
            {
                if (source.GetValueNames().Any(x => String.Equals(x, name, StringComparison.OrdinalIgnoreCase)))
                    throw new InvalidOperationException("Une entrée de ce nom existe déjà : elle n'a pas été remplacée.");
                source.SetValue(name, raw, (RegistryValueKind)k);
                source.Flush();
                if (!EqualRaw(source.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames), raw))
                    throw new IOException("La restauration n'a pas pu être vérifiée.");
            }
        }

        private static void RestoreFile(string id, RegistryKey b)
        {
            string original = Convert.ToString(b.GetValue("Original", ""));
            string scope = Convert.ToString(b.GetValue("Scope", "User"));
            if ((scope != "User" && scope != "Common") || !IsStartupFolder(original, scope == "User"))
                throw new InvalidOperationException("Emplacement de sauvegarde invalide.");
            string saved = Path.Combine(BackupDir, id + ".desactive");
            if (File.Exists(original)) throw new InvalidOperationException("Un fichier de ce nom existe déjà : il n'a pas été remplacé.");
            if (!File.Exists(saved)) throw new InvalidOperationException("Le fichier sauvegardé est introuvable.");
            string hash = Convert.ToString(b.GetValue("FileHash", ""));
            if (!String.IsNullOrEmpty(hash) && FileSignature(saved) != hash)
                throw new InvalidOperationException("La copie sauvegardée a changé ; restauration annulée.");
            File.Move(saved, original);
        }

        private static void RestoreTask(RegistryKey b)
        {
            string path = Convert.ToString(b.GetValue("TaskPath", ""));
            string signature = Convert.ToString(b.GetValue("Signature", ""));
            if (String.IsNullOrEmpty(signature)) throw new InvalidOperationException("Sauvegarde de tâche incomplète.");
            dynamic task = OpenTask(path);
            if (Convert.ToBoolean(task.Enabled)) throw new InvalidOperationException("La tâche est déjà activée : aucune modification.");
            if (TaskSignature(Convert.ToString(task.Xml)) != signature)
                throw new InvalidOperationException("La tâche a changé depuis sa désactivation : elle n'a pas été modifiée.");
            task.Enabled = true;
            if (!Convert.ToBoolean(task.Enabled) || TaskSignature(Convert.ToString(task.Xml)) != signature)
                throw new InvalidOperationException("La restauration de la tâche n'a pas pu être vérifiée.");
        }

        private static void RestoreService(RegistryKey b)
        {
            string name = Convert.ToString(b.GetValue("ServiceId", ""));
            string originalMode = Convert.ToString(b.GetValue("OriginalMode", ""));
            string savedPath = Convert.ToString(b.GetValue("ServicePath", ""));
            int before = Convert.ToInt32(b.GetValue("DelayedBefore", -1));
            int after = Convert.ToInt32(b.GetValue("DelayedAfter", -1));
            if ((originalMode != "Auto" && originalMode != "Manual") || before < 0 || after < 0)
                throw new InvalidOperationException("Sauvegarde du service incomplète.");
            using (ManagementObject service = OpenService(name))
            {
                if (Convert.ToString(service["StartMode"]) != "Disabled" || Convert.ToString(service["PathName"]) != savedPath ||
                    ServiceDelayedFlag(name) != after)
                    throw new InvalidOperationException("Le service a changé depuis sa désactivation : il n'a pas été modifié.");
                SetServiceMode(service, originalMode == "Auto" ? "Automatic" : "Manual");
                service.Get();
                if (Convert.ToString(service["StartMode"]) != originalMode)
                    throw new InvalidOperationException("La restauration du service n'a pas pu être vérifiée.");
                if (ServiceDelayedFlag(name) != before) SetServiceDelayedFlag(name, before);
                if (ServiceDelayedFlag(name) != before)
                    throw new InvalidOperationException("Le délai de démarrage du service n'a pas pu être restauré.");
            }
        }
    }

    internal sealed class StartupEntry
    {
        public string Name, ValueName, Source, Detail, Status, Kind, Path, ServiceId, Mode, Signature;
        public bool IsAI, IsUser, Protected;
        public long FileSize, FileTicks;
        public RegistryValueKind ValueKind;
        public RegistryView View;
    }
    internal sealed class BackupEntry
    {
        public string Id, Kind, Name, When, Detail;
        public bool RequiresAdmin;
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
            Text = "Au Bon Livre — Démarrage léger V2";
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
                "Choisis une ligne, y compris sensible. Les services et tâches peuvent concerner tous les comptes. Certaines applis Windows ne sont pas listées.";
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
                    string clue = e.Protected ? "Sensible — vérifie avant" : e.IsAI ? "IA possible — à vérifier" : !e.IsUser ? "Tous comptes / admin" : "À examiner";
                    int i = startupGrid.Rows.Add(e.Name, e.Source, e.Status, clue);
                    startupGrid.Rows[i].Tag = e;
                    if (e.Protected) startupGrid.Rows[i].DefaultCellStyle.BackColor = Color.FromArgb(255, 234, 230);
                    else if (e.IsAI) startupGrid.Rows[i].DefaultCellStyle.BackColor = Color.FromArgb(255, 249, 218);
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
        private bool RequireAdmin(bool required)
        {
            if (!required) return true;
            using (WindowsIdentity identity = WindowsIdentity.GetCurrent())
            {
                if (new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator)) return true;
                string msg = "Cette action concerne Windows ou tous les comptes et demande les droits administrateur.\n\n" +
                    "L'outil doit se rouvrir en administrateur. Confirme la demande de Windows, puis sélectionne à nouveau l'élément.";
                if (MessageBox.Show(this, msg, "Autorisation administrateur", MessageBoxButtons.YesNo,
                    MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return false;
                try
                {
                    string sid = identity.User.Value;
                    ProcessStartInfo start = new ProcessStartInfo(Assembly.GetExecutingAssembly().Location, "--same-user \"" + sid + "\"");
                    start.Verb = "runas";
                    start.UseShellExecute = true;
                    Process started = Process.Start(start);
                    if (started == null) throw new InvalidOperationException("Windows n'a pas rouvert le programme.");
                    Close();
                }
                catch (Exception ex) { MessageBox.Show(this, ex.Message, "Ouverture administrateur annulée ou impossible"); }
                return false;
            }
        }

        private void DisableClicked(object sender, EventArgs args)
        {
            StartupEntry e = Selected<StartupEntry>(startupGrid);
            if (e == null) { MessageBox.Show(this, "Clique d'abord sur l'élément à désactiver."); return; }
            if (e.Kind == "Task" && e.Status == "Désactivée")
            { MessageBox.Show(this, "Cette tâche est déjà désactivée."); return; }
            if (e.Kind == "Service" && e.Mode == "Disabled")
            { MessageBox.Show(this, "Ce service est déjà désactivé."); return; }
            if (!RequireAdmin(!e.IsUser)) return;

            string consequence = e.Kind == "Service" ?
                "Le service sera désactivé pour tous les comptes. Il ne pourra plus se lancer, même à la demande, avant restauration. S'il fonctionne déjà, il ne sera pas arrêté maintenant." :
                e.Kind == "Task" ? "La tâche sera désactivée pour tous ses déclencheurs, pas seulement au démarrage." :
                e.Kind == "File" ? "Le fichier sera déplacé hors du dossier Démarrage. Si c'est un programme plutôt qu'un raccourci, son emplacement changera jusqu'à restauration." :
                "Son entrée sera retirée du démarrage " + (e.IsUser ? "de ton compte." : "de tous les comptes.");
            string sensitive = e.Protected ?
                "\n\nATTENTION : cet élément peut concerner Windows, un pilote ou la sécurité. Le désactiver peut gêner le PC ou réduire sa protection." : "";
            string prior = e.Status == "Désactivé dans Windows" ?
                "\n\nWindows le signale déjà désactivé. Son état Windows actuel sera conservé si tu le restaures." : "";
            string message = "Désactiver « " + e.Name + " » ?\n\n" + consequence + sensitive + prior +
                "\n\nUne sauvegarde sera conservée dans l'onglet Restaurer. Certains éléments peuvent être protégés par Windows et refuser le changement." +
                "\n\nOrigine : " + e.Source + "\nCommande / chemin : " + e.Detail;
            if (MessageBox.Show(this, message, e.Protected ? "Confirmer — élément sensible" : "Confirmer la désactivation",
                MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            try
            {
                if (e.Kind == "Registry") Program.DisableRegistry(e);
                else if (e.Kind == "File") Program.DisableFile(e);
                else if (e.Kind == "Service") Program.DisableService(e);
                else if (e.Kind == "Task") Program.DisableTask(e);
                else throw new InvalidOperationException("Type d'élément inconnu.");
                RefreshAll(); status.Text = "Désactivé : " + e.Name + ". Une sauvegarde figure dans Restaurer.";
            }
            catch (Exception ex) { MessageBox.Show(this, ex.Message, "Impossible de désactiver", MessageBoxButtons.OK, MessageBoxIcon.Warning); RefreshAll(); }
        }

        private void RestoreClicked(object sender, EventArgs args)
        {
            BackupEntry e = Selected<BackupEntry>(backupGrid);
            if (e == null) { MessageBox.Show(this, "Clique d'abord sur l'élément à restaurer."); return; }
            if (!RequireAdmin(e.RequiresAdmin)) return;
            if (MessageBox.Show(this, "Restaurer « " + e.Name + " » à son état précédent ?",
                "Confirmer la restauration", MessageBoxButtons.YesNo, MessageBoxIcon.Question,
                MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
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
                MessageBox.Show(this, "L’arrêt immédiat de ce processus sensible est bloqué ou son identité ne peut pas être vérifiée. Pour modifier son démarrage, utilise l’onglet Au démarrage.", "Action bloquée");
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
                    b.AppendLine("APPLICATIONS AU DÉMARRAGE, SERVICES ET TÂCHES");
                    foreach (DataGridViewRow row in startupGrid.Rows)
                    {
                        StartupEntry e = row.Tag as StartupEntry;
                        if (e == null) continue;
                        b.AppendLine(CleanLine(e.Name) + " | " + CleanLine(e.Source) + " | " +
                            CleanLine(e.Status) + " | " + (e.Protected ? "Sensible — vérification recommandée" : e.IsAI ? "IA possible" : "À examiner"));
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
                    b.AppendLine("Limites : tâches au démarrage ou à la connexion, ainsi que les tâches et services correspondant aux noms d'IA recherchés. Certaines applications Windows sont absentes. L'indice IA est à vérifier.");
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
        private static void RunTool(string program, string arguments)
        {
            ProcessStartInfo p = new ProcessStartInfo(program, arguments) {
                UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, CreateNoWindow = true
            };
            using (Process process = Process.Start(p))
            {
                string output = process.StandardOutput.ReadToEnd();
                string errors = process.StandardError.ReadToEnd();
                process.WaitForExit();
                if (process.ExitCode != 0) throw new Exception(program + " : " + output + " " + errors);
            }
        }
        public static void Run()
        {
            string name = "ABL_test_" + Guid.NewGuid().ToString("N");
            string raw = @"C:\Windows\System32\cmd.exe /c echo %TEMP%";
            string id1 = null, id2 = null, id3 = null, id4 = null, id5 = null, id6 = null, id7 = null, id8 = null, id9 = null, id10 = null;
            string machineName = name + "_machine";
            string machine32Name = name + "_machine32";
            string legacyName = name + "_legacy";
            string taskName = name + "_nova_task";
            string serviceName = name + "_service";
            string commonFolder = Environment.GetFolderPath(Environment.SpecialFolder.CommonStartup);
            string commonShortcut = Path.Combine(commonFolder, name + "_common.lnk");
            string startupFolder = Environment.GetFolderPath(Environment.SpecialFolder.Startup);
            Directory.CreateDirectory(startupFolder);
            string shortcut = Path.Combine(startupFolder, name + ".lnk");
            string legacyShortcut = Path.Combine(startupFolder, name + "_legacy.lnk");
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
                    IsUser = true, ValueKind = RegistryValueKind.ExpandString, Protected = true };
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

                using (WindowsIdentity identity = WindowsIdentity.GetCurrent())
                    Assert(new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator), "tests administrateur");

                using (RegistryKey root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
                using (RegistryKey k = root.CreateSubKey(Program.UserRun))
                    k.SetValue(machineName, raw, RegistryValueKind.ExpandString);
                StartupEntry machine = new StartupEntry { Name = machineName, ValueName = machineName, Detail = raw,
                    Kind = "Registry", IsUser = false, View = RegistryView.Registry64,
                    ValueKind = RegistryValueKind.ExpandString, Protected = true };
                id4 = Program.DisableRegistry(machine);
                using (RegistryKey root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
                using (RegistryKey k = root.OpenSubKey(Program.UserRun))
                    Assert(!k.GetValueNames().Contains(machineName), "désactivation registre tous comptes");
                Assert(Program.GetBackups().Any(x => x.Id == id4 && x.RequiresAdmin), "sauvegarde administrateur");
                Program.Restore(id4); id4 = null;
                using (RegistryKey root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
                using (RegistryKey k = root.OpenSubKey(Program.UserRun))
                    Assert((string)k.GetValue(machineName, null, RegistryValueOptions.DoNotExpandEnvironmentNames) == raw,
                        "restauration registre tous comptes");

                Directory.CreateDirectory(commonFolder);
                File.WriteAllText(commonShortcut, "commun et réversible");
                StartupEntry common = new StartupEntry { Name = name, Path = commonShortcut, Kind = "File", IsUser = false, Protected = true };
                id5 = Program.DisableFile(common);
                Assert(!File.Exists(commonShortcut), "désactivation dossier commun");
                Program.Restore(id5); id5 = null;
                Assert(File.ReadAllText(commonShortcut) == "commun et réversible", "restauration dossier commun");

                RunTool("schtasks.exe", "/Create /TN \"" + taskName + "\" /SC ONLOGON /RU SYSTEM /TR \"C:\\Windows\\System32\\cmd.exe /c exit 0\" /F");
                dynamic task = Program.OpenTask("\\" + taskName);
                StartupEntry scheduled = new StartupEntry { Name = taskName, Kind = "Task", IsUser = false,
                    Path = "\\" + taskName, Protected = true, Signature = Program.TaskSignature(Convert.ToString(task.Xml)) };
                Assert(Program.IsStartupTask(Convert.ToString(task.Xml)), "déclencheur de connexion détecté");
                id6 = Program.DisableTask(scheduled);
                Assert(!Convert.ToBoolean(task.Enabled), "désactivation de tâche sensible");
                task.Enabled = true;
                bool taskConflict = false;
                try { Program.Restore(id6); } catch (InvalidOperationException) { taskConflict = true; }
                Assert(taskConflict && Convert.ToBoolean(task.Enabled), "refus de restaurer une tâche déjà modifiée");
                task.Enabled = false;
                Program.Restore(id6); id6 = null;
                Assert(Convert.ToBoolean(task.Enabled), "restauration de tâche");

                RunTool("sc.exe", "create " + serviceName + " binPath= C:\\Windows\\System32\\cmd.exe start= auto");
                RunTool("sc.exe", "config " + serviceName + " start= delayed-auto");
                using (ManagementObject testService = Program.OpenService(serviceName))
                {
                    Assert(Program.ServiceDelayedFlag(serviceName) == 1, "configuration de départ différée");
                    StartupEntry service = new StartupEntry { Name = serviceName, ServiceId = serviceName, Kind = "Service",
                        Detail = Convert.ToString(testService["PathName"]), Mode = Convert.ToString(testService["StartMode"]),
                        IsUser = false, Protected = true };
                    id7 = Program.DisableService(service);
                }
                using (ManagementObject testService = Program.OpenService(serviceName))
                    Assert(Convert.ToString(testService["StartMode"]) == "Disabled", "désactivation de service sensible");
                int delayAfterDisable = Program.ServiceDelayedFlag(serviceName);
                RunTool("sc.exe", "config " + serviceName + " start= demand");
                bool serviceConflict = false;
                try { Program.Restore(id7); } catch (InvalidOperationException) { serviceConflict = true; }
                Assert(serviceConflict, "refus de restaurer un service déjà modifié");
                using (ManagementObject changedService = Program.OpenService(serviceName))
                    Assert(Convert.ToString(changedService["StartMode"]) == "Manual", "service modifié conservé");
                RunTool("sc.exe", "config " + serviceName + " start= disabled");
                if (Program.ServiceDelayedFlag(serviceName) != delayAfterDisable)
                    Program.SetServiceDelayedFlag(serviceName, delayAfterDisable);
                Program.Restore(id7); id7 = null;
                using (ManagementObject testService = Program.OpenService(serviceName))
                    Assert(Convert.ToString(testService["StartMode"]) == "Auto" && Program.ServiceDelayedFlag(serviceName) == 1,
                        "restauration du service automatique différé");

                using (RegistryKey root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry32))
                using (RegistryKey k = root.CreateSubKey(Program.UserRun))
                    k.SetValue(machine32Name, raw, RegistryValueKind.ExpandString);
                StartupEntry machine32 = new StartupEntry { Name = machine32Name, ValueName = machine32Name, Detail = raw,
                    Kind = "Registry", IsUser = false, View = RegistryView.Registry32,
                    ValueKind = RegistryValueKind.ExpandString, Protected = true };
                id8 = Program.DisableRegistry(machine32);
                using (RegistryKey root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry32))
                using (RegistryKey k = root.OpenSubKey(Program.UserRun))
                    Assert(!k.GetValueNames().Contains(machine32Name), "désactivation registre 32 bits");
                Program.Restore(id8); id8 = null;
                using (RegistryKey root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry32))
                using (RegistryKey k = root.OpenSubKey(Program.UserRun))
                    Assert((string)k.GetValue(machine32Name, null, RegistryValueOptions.DoNotExpandEnvironmentNames) == raw,
                        "restauration registre 32 bits");

                id9 = Guid.NewGuid().ToString("N");
                using (RegistryKey b = Registry.CurrentUser.CreateSubKey(Program.BackupRoot + "\\" + id9))
                {
                    b.SetValue("Kind", "Registry");
                    b.SetValue("Name", legacyName);
                    b.SetValue("ValueKind", (int)RegistryValueKind.ExpandString, RegistryValueKind.DWord);
                    b.SetValue("Raw", raw, RegistryValueKind.ExpandString);
                }
                Program.Restore(id9); id9 = null;
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.UserRun))
                    Assert((string)k.GetValue(legacyName, null, RegistryValueOptions.DoNotExpandEnvironmentNames) == raw,
                        "restauration d'une ancienne sauvegarde registre");

                id10 = Guid.NewGuid().ToString("N");
                Directory.CreateDirectory(Program.BackupDir);
                File.WriteAllText(Path.Combine(Program.BackupDir, id10 + ".desactive"), "sauvegarde ancienne");
                using (RegistryKey b = Registry.CurrentUser.CreateSubKey(Program.BackupRoot + "\\" + id10))
                {
                    b.SetValue("Kind", "File");
                    b.SetValue("Name", Path.GetFileName(legacyShortcut));
                    b.SetValue("Original", legacyShortcut);
                }
                Program.Restore(id10); id10 = null;
                Assert(File.ReadAllText(legacyShortcut) == "sauvegarde ancienne", "restauration d'une ancienne sauvegarde fichier");
            }
            finally
            {
                try { using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.UserRun, true)) if (k != null) { k.DeleteValue(name, false); k.DeleteValue(legacyName, false); } } catch { }
                try { if (File.Exists(shortcut)) File.Delete(shortcut); } catch { }
                try { if (File.Exists(legacyShortcut)) File.Delete(legacyShortcut); } catch { }
                try { if (File.Exists(commonShortcut)) File.Delete(commonShortcut); } catch { }
                try { using (RegistryKey root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
                    using (RegistryKey k = root.OpenSubKey(Program.UserRun, true)) if (k != null) k.DeleteValue(machineName, false); } catch { }
                try { using (RegistryKey root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry32))
                    using (RegistryKey k = root.OpenSubKey(Program.UserRun, true)) if (k != null) k.DeleteValue(machine32Name, false); } catch { }
                try { RunTool("schtasks.exe", "/Delete /TN \"" + taskName + "\" /F"); } catch { }
                try { RunTool("sc.exe", "delete " + serviceName); } catch { }
                foreach (string id in new string[] { id1, id2, id3, id4, id5, id6, id7, id8, id9, id10 })
                {
                    if (id == null) continue;
                    try { using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Program.BackupRoot, true)) if (k != null) k.DeleteSubKeyTree(id, false); } catch { }
                    try { string p = Path.Combine(Program.BackupDir, id + ".desactive"); if (File.Exists(p)) File.Delete(p); } catch { }
                }
            }
        }
    }
}