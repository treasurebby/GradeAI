# Grade AI demo video: 3 minutes

Before you record: in a terminal run `python server.py`, open http://127.0.0.1:8000 and press **Reset**.
Record the browser with a screen recorder (Windows: Win+Alt+R in the Xbox Game Bar, or OBS).

| Time | On screen | Say |
|---|---|---|
| 0:00–0:20 | Dashboard, top bar | "This is Grade AI. Three AI agents mark theory exam scripts together, and the network checks their work before anyone trusts it. The lecturer stays in control." |
| 0:20–0:45 | **Agents** table | "Each agent has a profile: what it can do, who owns it, what data it may access, and a trust score. Everyone starts at 0.40. Below 0.30, an agent gets no work." |
| 0:45–1:15 | Press **Run marking**, watch Activity | "I only ask for a reader. The reader discovers a marker and the marker discovers a reporter, by skill, permission and trust. Every message is signed. Here the check passes and trust goes up." Open one result: "Every mark quotes the student's own words and gives a reason. It's a DRAFT until I approve." |
| 1:15–1:35 | Press **Run marking**, then **STOP ALL** within 2 seconds | "I can stop everything at any time. The late result is discarded, see 'discarded' in the log." Press **Restart**. |
| 1:35–2:30 | Press **1. Impersonation**, **2. Fake reviews**, **3. Bad work**, pausing on each table | 1: "A look-alike name, a forged message and a replay are all blocked. The forgery is signed with the attacker's own key, so we know who did it: 0.40 to 0.20." 2: "Sock-puppets, same-owner reviews and reviews without shared work are blocked. The reviewer pays, so you can't frame a rival." 3: "A lazy marker gives full marks. Its quotes aren't in the answers, so it fails, drops to 0.20, and the honest marker finishes the job." |
| 2:30–2:50 | Press **Known gap** | "Here's what gets through: a marker that removes one mark from one student passes every check, and its trust goes up. Only human review catches it. That's why the lecturer approves." |
| 2:50–3:00 | Press **Run marking**, then **Approve and release** | "So the lecturer reviews the draft and releases it. Faster marking you can question: every mark shows its reason." |
