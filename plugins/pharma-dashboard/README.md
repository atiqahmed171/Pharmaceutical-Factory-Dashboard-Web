# pharma-dashboard

A Claude Code plugin that keeps a compact project dashboard for the sample pharmaceutical plant in a pane beside the chat. It shows the selling price, direct cost, overhead, profit, man-hours, specified vs estimated duration, the tender adjustment, selling price by discipline (each discipline in its own colour) and a short watch list for long-lead items, brands and value engineering, with a link to the full interactive dashboard.

The pane opens when a session starts; reopen it any time with `/pharma-dashboard`. All figures are fictional sample data.

## Install

At the prompt of a Claude Code session:

```
/plugin marketplace add atiqahmed171/pharmaceutical-factory-dashboard-web
/plugin install pharma-dashboard@pharma-dashboard-marketplace
```
