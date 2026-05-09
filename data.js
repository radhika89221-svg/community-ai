const schemes = [
    {
        id: 1,
        name: "Pradhan Mantri Awas Yojana",
        category: "Housing",
        benefits: "Financial assistance for building a house with low-interest rates.",
        eligibility: "Annual income below Rs. 6 Lakhs, family must not own a pucca house.",
        documents: ["Aadhar Card", "Income Certificate", "Address Proof", "Bank Passbook"],
        status: "High Match",
        apply_url: "https://pmaymis.gov.in/"
    },
    {
        id: 2,
        name: "Skill India Mission",
        category: "Education",
        benefits: "Free vocational training and certification for youth.",
        eligibility: "Aged 18-35, basic education completed.",
        documents: ["Aadhar Card", "Educational Certificates", "Photographs"],
        status: "Eligible",
        apply_url: "https://www.skillindiadigital.gov.in/"
    },
    {
        id: 3,
        name: "Startup India Seed Fund",
        category: "Business",
        benefits: "Seed funding up to Rs. 20 Lakhs for early-stage startups.",
        eligibility: "DPIIT recognized startup, less than 2 years old.",
        documents: ["Startup Registration", "Pitch Deck", "PAN Card"],
        status: "Match Found",
        apply_url: "https://www.startupindia.gov.in/"
    }
];

const jobs = [
    {
        id: 1,
        title: "Frontend Developer",
        company: "TechNova Solutions",
        location: "Bangalore (Remote)",
        skills: ["React", "TailwindCSS", "JavaScript"],
        match: 95,
        type: "Full-time",
        apply_url: "https://www.ncs.gov.in/"
    },
    {
        id: 2,
        title: "Community Outreach Lead",
        company: "CivicSync NGO",
        location: "Mumbai",
        skills: ["Communication", "Planning", "Local Language"],
        match: 88,
        type: "Contract",
        apply_url: "https://www.ncs.gov.in/"
    },
    {
        id: 3,
        title: "Junior Data Analyst",
        company: "DataMinds Inc.",
        location: "Hyderabad",
        skills: ["Excel", "SQL", "Python"],
        match: 72,
        type: "Full-time",
        apply_url: "https://www.ncs.gov.in/"
    }
];

const workflowSteps = [
    { name: "User", icon: "user" },
    { name: "Master AI Agent", icon: "cpu" },
    { name: "Scheme Agent / Job Agent", icon: "search" },
    { name: "Eligibility Agent", icon: "check-circle" },
    { name: "Notification Agent", icon: "bell" }
];

export { schemes, jobs, workflowSteps };
