// PropKilla - file logger, heartbeat and alert sinks (no NinjaTrader dependencies).
using System;
using System.Collections.Generic;
using System.Collections.Specialized;
using System.Globalization;
using System.IO;
using System.Net;
using System.Threading;

namespace PropKilla.Core
{
    public enum PkLevel { Info, Warn, Error, Incident }

    public interface IPkLog { void Write(PkLevel level, string message); }
    public interface IAlertSink { void Send(PkLevel level, string text); }

    public class NullAlertSink : IAlertSink { public void Send(PkLevel level, string text) { } }

    /// <summary>Append-only daily log file. Never throws: a logging failure must not take the strategy down.</summary>
    public class FileLog : IPkLog
    {
        private readonly string dir, prefix;
        private readonly object gate = new object();
        public int WriteFailures { get; private set; }

        public FileLog(string directory, string filePrefix) { dir = directory; prefix = filePrefix; }

        public void Write(PkLevel level, string message)
        {
            try
            {
                DateTime now = DateTime.UtcNow;
                string line = now.ToString("yyyy-MM-ddTHH:mm:ss.fffZ", CultureInfo.InvariantCulture) + "\t" + level + "\t"
                              + (message ?? "").Replace("\r", " ").Replace("\n", " ");
                lock (gate)
                {
                    Directory.CreateDirectory(dir);
                    File.AppendAllText(Path.Combine(dir, prefix + "_" + now.ToString("yyyyMMdd", CultureInfo.InvariantCulture) + ".log"), line + Environment.NewLine);
                }
            }
            catch (Exception) { WriteFailures++; }
        }
    }

    /// <summary>
    /// Tracks liveness: when market data last arrived and when the strategy last ran. Also writes a small
    /// heartbeat file so an outside watchdog (or a human) can see the bot is alive.
    /// </summary>
    public class Heartbeat
    {
        public int DataStaleSeconds = 30;        // no market data for this long while in session = stale feed
        public int WriteEverySeconds = 15;
        private DateTime lastData = DateTime.MinValue, lastWrite = DateTime.MinValue;
        private readonly string path;
        public int WriteFailures { get; private set; }

        public Heartbeat(string heartbeatFilePath) { path = heartbeatFilePath; }

        public void OnMarketData(DateTime nowUtc) { lastData = nowUtc; }
        public DateTime LastDataUtc { get { return lastData; } }

        public bool IsDataStale(DateTime nowUtc)
        {
            return lastData == DateTime.MinValue || (nowUtc - lastData).TotalSeconds > DataStaleSeconds;
        }

        /// <summary>Write the heartbeat file if it is due. status is a short one-line summary.</summary>
        public bool Beat(DateTime nowUtc, string status)
        {
            if ((nowUtc - lastWrite).TotalSeconds < WriteEverySeconds) return false;
            lastWrite = nowUtc;
            if (string.IsNullOrEmpty(path)) return true;
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                File.WriteAllText(path, nowUtc.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture) + "\t" + status + Environment.NewLine);
            }
            catch (Exception) { WriteFailures++; }
            return true;
        }
    }

    /// <summary>
    /// Telegram alerts sent straight from the platform (no second process, no bridge).
    /// The bot token and chat id are read from the environment variables PROPKILLA_TELEGRAM_BOT_TOKEN and
    /// PROPKILLA_TELEGRAM_CHAT_ID. They are never written to logs. Sends run on a background thread and
    /// failures are swallowed: an alert problem must never block trading logic.
    /// </summary>
    public class TelegramAlertSink : IAlertSink
    {
        public const string TokenVar = "PROPKILLA_TELEGRAM_BOT_TOKEN";
        public const string ChatVar = "PROPKILLA_TELEGRAM_CHAT_ID";
        private readonly string token, chat, tag;
        private readonly Queue<string> queue = new Queue<string>();
        private readonly object gate = new object();
        private bool draining;
        public int MaxQueued = 50;
        public int Failures { get; private set; }
        public int Sent { get; private set; }

        public TelegramAlertSink(string tag)
        {
            this.tag = tag;
            token = ReadVar(TokenVar);
            chat = ReadVar(ChatVar);
        }

        private static string ReadVar(string name)
        {
            string v = Environment.GetEnvironmentVariable(name);
            if (string.IsNullOrEmpty(v)) v = Environment.GetEnvironmentVariable(name, EnvironmentVariableTarget.User);
            return (v ?? "").Trim();
        }

        public bool IsConfigured { get { return token.Length > 0 && chat.Length > 0; } }

        public void Send(PkLevel level, string text)
        {
            if (!IsConfigured) return;
            string body = "[" + tag + "] " + level.ToString().ToUpperInvariant() + ": " + text;
            if (body.Length > 3500) body = body.Substring(0, 3500);
            lock (gate)
            {
                if (queue.Count >= MaxQueued) { Failures++; return; }
                queue.Enqueue(body);
                if (draining) return;
                draining = true;
            }
            ThreadPool.QueueUserWorkItem(Drain);
        }

        private void Drain(object unused)
        {
            while (true)
            {
                string body;
                lock (gate)
                {
                    if (queue.Count == 0) { draining = false; return; }
                    body = queue.Dequeue();
                }
                try
                {
                    ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
                    using (WebClient wc = new WebClient())
                    {
                        NameValueCollection form = new NameValueCollection();
                        form["chat_id"] = chat;
                        form["text"] = body;
                        form["disable_web_page_preview"] = "true";
                        wc.UploadValues("https://api.telegram.org/bot" + token + "/sendMessage", form);
                    }
                    Sent++;
                }
                catch (Exception) { Failures++; }
                Thread.Sleep(350);   // stay far below Telegram's rate limit
            }
        }
    }
}
