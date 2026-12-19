# AI-Powered Autonomous SOC & Threat Detection Pipeline

An automated Security Operations Center (SOC) pipeline built using **Wazuh SIEM**, **n8n Workflow Automation**, **Google Gemini AI**, and **Telegram**.

## Architecture

[Attacker] --> [Ubuntu Logs & Honeypot] --> [Wazuh SIEM] --> [n8n] --> [Gemini AI] --> [Telegram Alert]

## Detection Rules (MITRE Tatt&CK)

- Rule 100003: Privilege Escalation via Failed sudo (T1548.003) - Level 10
- Rule 100004: Web Honeypot 404 Directory Probe (T1595.003) - Level 3
- Rule 100005: Web Directory Fuzzing / Recon Flood (T1595.003) - Level 10
