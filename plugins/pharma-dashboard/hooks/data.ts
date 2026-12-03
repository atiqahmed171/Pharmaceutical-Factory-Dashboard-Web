// Sample (fictional) figures, generated from demo/data/dashboard-data.json
export const DATA = {
  "project": "Sample Pharmaceutical Plant",
  "client": "Sample Client Co.",
  "location": "Industrial City, Sample Region",
  "tender": "JAN 2026",
  "selling": 97963812,
  "direct": 74125160,
  "indirect": 13342529,
  "profit": 10496123,
  "manhours": 532393,
  "specDays": 400,
  "estDays": 426,
  "tadAdd": 2414056,
  "tadOmit": -13127755,
  "tadNet": -10713699,
  "disciplines": [
    {
      "name": "General Requirements",
      "selling": 494418,
      "direct": 374106,
      "manhours": 4559
    },
    {
      "name": "Civil & Structural",
      "selling": 23730034,
      "direct": 17955534,
      "manhours": 239802
    },
    {
      "name": "Architectural",
      "selling": 13478255,
      "direct": 10198438,
      "manhours": 109898
    },
    {
      "name": "Equipment & Conveying",
      "selling": 574069,
      "direct": 434374,
      "manhours": 29
    },
    {
      "name": "Electrical",
      "selling": 31325795,
      "direct": 23702932,
      "manhours": 61785
    },
    {
      "name": "Mechanical",
      "selling": 28361239,
      "direct": 21459776,
      "manhours": 116320
    }
  ],
  "longLead": {
    "total": 82,
    "critical": 14
  },
  "brands": {
    "total": 82,
    "compliant": 24,
    "deviation": 17
  },
  "veSaving": 1710599,
  "veCount": 9
} as const
