I need help with this hackerthon challenge that we are given.
Let's start first planning together what we need to do and I need different options on how can we do it and what's the best approch, what are the prons and cons of each one:
here's the challenge:
Mailbox Watch – Reliable Email Monitoring & Alerting
The Goal
• Design and implement a configurable mailbox monitoring 
service that ensures critical emails arrive within expected 
time windows.
• The system must:
• Monitor one or more mailboxes
• Detect emails containing required keywords or 
patterns
• Validate delivery timing
• Trigger alerts when expected emails are missing
• The goal is to build a reliable, configurable and production
ready prototype suitable for enterprise use.
The Challenge
• Many business processes depend on scheduled or 
expected emails (reports, integrations, system 
outputs).
• If those emails are delayed or missing, downstream 
systems may fail silently.
• Your task is to build a monitoring solution that:
• Continuously checks configured mailboxes
• Tracks last arrival time per keyword or keyword 
group
• Detects when expected delivery windows are 
exceeded
• Sends alert notifications
• Avoids duplicate alerts
General
The application is a monitoring and alerting service designed to ensure the timely arrival of specific emails in a mailbox. It continuously observes 
one or more mailboxes and checks for incoming messages that contain predefined keywords or phrases. These keywords represent expected emails 
that must arrive within a configured time window.
For each monitored keyword or keyword group, the application tracks the timestamp of the most recent matching email. If no email containing the required 
keywords is received within the defined interval, the application automatically triggers an alert notification, typically by sending an email to designated 
recipients. This allows operations or support teams to quickly detect missing or delayed emails that may indicate upstream system failures or process 
interruptions.
The application is configurable and operates autonomously. Administrators can define monitored mailboxes, keywords, expected arrival intervals, 
polling frequency, and alert recipients without modifying application code. The service maintains state across restarts to ensure accurate time tracking and 
avoids generating duplicate alerts for the same missing-email condition.
Designed for reliability and security, the application uses secure mail access methods, handles temporary connectivity issues gracefully, and provides 
logging and health information for observability. It can be deployed as a scheduled job or a long-running service, including in containerized or cloud-native 
environments, making it suitable for enterprise monitoring scenarios.
The application includes a web-based user interface that provides real-time visibility into the monitoring status of all configured keywords. The UI 
presents a clear, consolidated view showing each keyword or keyword group, the timestamp of the last matching email received, the configured expected 
arrival interval, and the current status (for example: OK, Warning, or Alert). This allows users to quickly identify missing or delayed emails without waiting 
for alert notifications. The interface also displays overall system health indicators, such as the last successful mailbox check and any active alerts, 
enabling operators to assess the state of the monitoring service at a glance. The UI is designed to be read-only by default, with optional role-based 
access controls if configuration management is exposed through the interface.

and here's are some of the criteria as well:
Hackathon:
Mailbox Watch – Reliable Email Monitoring & Alerting
The Goal
• Design and implement a configurable mailbox monitoring 
service that ensures critical emails arrive within expected 
time windows.
• The system must:
• Monitor one or more mailboxes
• Detect emails containing required keywords or 
patterns
• Validate delivery timing
• Trigger alerts when expected emails are missing
• The goal is to build a reliable, configurable and production
ready prototype suitable for enterprise use.
The Challenge
• Many business processes depend on scheduled or 
expected emails (reports, integrations, system 
outputs).
• If those emails are delayed or missing, downstream 
systems may fail silently.
• Your task is to build a monitoring solution that:
• Continuously checks configured mailboxes
• Tracks last arrival time per keyword or keyword 
group
• Detects when expected delivery windows are 
exceeded
• Sends alert notifications
• Avoids duplicate alerts
General
The application is a monitoring and alerting service designed to ensure the timely arrival of specific emails in a mailbox. It continuously observes 
one or more mailboxes and checks for incoming messages that contain predefined keywords or phrases. These keywords represent expected emails 
that must arrive within a configured time window.
For each monitored keyword or keyword group, the application tracks the timestamp of the most recent matching email. If no email containing the required 
keywords is received within the defined interval, the application automatically triggers an alert notification, typically by sending an email to designated 
recipients. This allows operations or support teams to quickly detect missing or delayed emails that may indicate upstream system failures or process 
interruptions.
The application is configurable and operates autonomously. Administrators can define monitored mailboxes, keywords, expected arrival intervals, 
polling frequency, and alert recipients without modifying application code. The service maintains state across restarts to ensure accurate time tracking and 
avoids generating duplicate alerts for the same missing-email condition.
Designed for reliability and security, the application uses secure mail access methods, handles temporary connectivity issues gracefully, and provides 
logging and health information for observability. It can be deployed as a scheduled job or a long-running service, including in containerized or cloud-native 
environments, making it suitable for enterprise monitoring scenarios.
The application includes a web-based user interface that provides real-time visibility into the monitoring status of all configured keywords. The UI 
presents a clear, consolidated view showing each keyword or keyword group, the timestamp of the last matching email received, the configured expected 
arrival interval, and the current status (for example: OK, Warning, or Alert). This allows users to quickly identify missing or delayed emails without waiting 
for alert notifications. The interface also displays overall system health indicators, such as the last successful mailbox check and any active alerts, 
enabling operators to assess the state of the monitoring service at a glance. The UI is designed to be read-only by default, with optional role-based 
access controls if configuration management is exposed through the interface.
Evaluation Criteria
Criterion
Problem Understanding & Scope Definition
Technical Approach & Prototype Quality
Operational & Production Readiness
Reliability, Security & Observability
Weight
20 %
30 %
Description
Did the team clearly understand the monitoring challenge? 
Is the scope well defined and realistic? Have they focused 
on solving the right problem effectively?
Does the solution work? Is the architecture clear and 
20 %
15 %
Presentation Clarity & Impact
15 %
modular? Is the implementation technically sound, reliable, 
and testable?
Can the solution realistically run as a service? Does it 
handle failures, retries, state persistence, configuration, and 
container deployment appropriately?
Are error handling, logging, and monitoring implemented 
clearly? Are secure protocols and credential handling 
considered?
Was the pitch clear, structured, and convincing? Did the 
team effectively demonstrate value and explain technical 
decisions?
Pitch Format 
1. Problem & Scope (3 min)
• What exactly did you implement?
• What did you intentionally leave out?
2. Architecture & Technical Approach (5 min)
• How does your system work?
• Why this architecture?
• How does configuration work?
3. Demo (5-6 min)
• Show monitoring
• Show alert trigger
• Show configuration
• Show logs or UI
4. Operational & Production Readiness (3-4 min)
• Deployment model
• Failure handling
• Scalability
• Security considerations
5. Q&A (Remaining time)
Max 20 minutes per Team
Pitch as if presenting to enterprise stakeholders!
Event Agenda
Day 1 – February 24
10:00– Challenge introduction by Istekki
11:00– Lunch
12:00– Istekki team on-site to answer any 
questions
After 15:00 – Teams may continue working  
independently at the premises
Day 2 – February 25
12:00– Istekki team on-site to answer any 
questions
Repository ready at 13! 
13:30 – Team pitches & wrap-up 