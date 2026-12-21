# Jordan salary data: sources

The Jordan salary estimate no longer relies only on what the language model remembers. Before the
model writes the estimate, the system looks up the candidate's job title in a table of published
Jordanian salary figures (`src/cv_agent/data/jordan_salaries.json`) and gives the model the
closest matches, the national averages and the minimum wage. The model then places the candidate
above or below those figures based on their experience. Every result lists the sources it used.

All figures are monthly gross salaries in Jordanian dinars (JOD). Data collected on 21 December 2026.

## Sources used

| # | Source | Publisher | What it gives | Link |
|---|--------|-----------|---------------|------|
| 1 | Average monthly wage per employee | Department of Statistics, Jordan (series published by CEIC Data) | National average wage: 569 JOD (2024), 551 JOD (2023). By occupation group: managers 1,465 (2023), professionals 710 (2024), technicians 609 (2024); clerks 449, craft workers 361, service and sales workers 325 (2016, the latest year published for these groups). | https://www.ceicdata.com/en/jordan/average-monthly-wage-per-employee |
| 2 | "Average monthly wage reaches JD544 in 2022 — DoS" | The Jordan Times, 30 April 2025, reporting Department of Statistics data | 2022 averages: public sector 646 JOD, private sector 493 JOD, men 561 JOD, women 503 JOD. | https://jordantimes.com/news/local/average-monthly-wage-reaches-jd544-2022-%E2%80%94-dos |
| 3 | "Jordan to boost private sector minimum wage to JD290 in 2025" | The Jordan Times, 16 December 2024 (decision of the Tripartite Committee for Labour Affairs, chaired by the Minister of Labour) | Minimum wage of 290 JOD a month, from 1 January 2025 to 31 December 2027. | https://jordantimes.com/news/local/jordan-boost-private-sector-minimum-wage-jd290-2025 |
| 4 | Engineers' salary scale (سلم رواتب المهندسين) | Jordan Engineers Association | Minimum salary for private-sector engineers by years since graduation, from 400 JOD (first year) to 1,350 JOD (more than 12 years); at least 20% more for managers and 50% more for senior experts. Council decision of 28 July 2008. | https://www.jea.org.jo/EBV4.0/Root_Storage/AR/%D8%B3%D9%84%D9%85_%D8%A7%D9%84%D8%B1%D9%88%D8%A7%D8%AA%D8%A8.pdf |
| 5 | Salaries in Jordan by job title | Bayt.com (salaries posted anonymously by employees) | Average monthly salary for 55 job titles (table below). | https://www.bayt.com/en/jordan/salaries/ |
| 6 | Salaries in Jordan | Levels.fyi (salaries submitted by employees, mostly at tech companies) | Median monthly pay: software engineer 1,050 JOD (25th percentile 644, 75th 2,499, 90th 3,415), data scientist 1,560, product manager 1,064, engineering manager 4,313, sales 634. | https://www.levels.fyi/t/software-engineer/locations/jordan |
| 7 | Professor salaries in Amman, Jordan | Glassdoor (salaries reported by employees) | Average base pay for professors in Amman of about 3,000 JOD a month, typical range 3,000 to 4,000 JOD. | https://www.glassdoor.co.in/Salaries/amman-jordan-professor-salary-SRCH_IL.0,12_IM1502_KO13,22.htm |
| 8 | Salaries and allowances regulation for University of Jordan staff (No. 111 of 2002) | University of Jordan, under the Official Jordanian Universities Law No. 42 of 2001 | Public university pay by rank: basic salary, plus a 135% specialisation allowance, plus a university allowance (professor 850, associate professor 625, assistant professor 465 JOD), plus 75 JOD for a department head and 125 JOD for a dean. Worked out without the head/dean allowance: professor 1,635 to 2,481, associate professor 1,391 to 1,485, assistant professor 951 to 1,130 JOD a month. | https://jordanianlaw.com/%D8%A7%D9%84%D8%A3%D9%86%D8%B8%D9%85%D8%A9/%D9%86%D8%B8%D8%A7%D9%85-%D8%A7%D9%84%D8%B1%D9%88%D8%A7%D8%AA%D8%A8-%D9%88%D8%A7%D9%84%D8%B9%D9%84%D8%A7%D9%88%D8%A7%D8%AA-%D9%84%D9%84%D8%B9%D8%A7%D9%85%D9%84%D9%8A%D9%86-%D9%81%D9%8A-%D8%A7%D9%84/ |

Levels.fyi reports yearly figures in US dollars for its percentiles. They were converted at the
fixed rate of 1 USD = 0.709 JOD and divided by 12. The medians are shown in JOD on the site itself.

## Bayt.com averages used (JOD per month)

Each title's page is `https://www.bayt.com/en/jordan/salaries/jobtitle/<title>/`, for example
https://www.bayt.com/en/jordan/salaries/jobtitle/software-engineer/.

| Job title | Average | Job title | Average |
|---|---|---|---|
| Software Engineer | 963 | Civil Engineer | 913 |
| Senior Software Engineer | 1,682 | Site Engineer | 797 |
| Software Developer | 905 | Mechanical Engineer | 1,008 |
| Web Developer | 715 | Electrical Engineer | 987 |
| Front-End Developer | 767 | Architect | 1,052 |
| Full-Stack Developer | 500 | Nurse | 654 |
| Mobile Developer | 1,037 | Pharmacist | 695 |
| QA Engineer | 948 | Doctor | 887 |
| Data Analyst | 826 | Dentist | 1,113 |
| Business Analyst | 1,233 | Physiotherapist | 708 |
| Network Engineer | 776 | Lab Technician | 809 |
| System Administrator | 933 | Medical Representative | 1,450 |
| IT Manager | 2,295 | Teacher | 474 |
| Project Manager | 2,530 | Sales Representative | 794 |
| Product Manager | 1,864 | Sales Manager | 2,229 |
| UI/UX Designer | 1,056 | Marketing Specialist | 891 |
| Graphic Designer | 702 | Marketing Manager | 2,498 |
| Accountant | 745 | HR Specialist | 638 |
| Senior Accountant | 1,015 | HR Manager | 1,671 |
| Chief Accountant | 1,285 | Recruiter | 1,200 |
| Financial Analyst | 1,454 | Customer Service Representative | 455 |
| Finance Manager | 2,916 | Call Center Agent | 394 |
| Auditor | 935 | Administrative Assistant | 600 |
| Lawyer | 923 | Secretary | 477 |
| Translator | 625 | Receptionist | 443 |
| Content Writer | 345 | Operations Manager | 2,172 |
| Procurement Officer | 1,091 | General Manager | 5,798 |
| Logistics Coordinator | 990 | | |

## Sources checked but not used

| Source | Why it is not used |
|--------|--------------------|
| LinkedIn Salary | LinkedIn no longer runs a public salary tool: linkedin.com/salary now returns "page not found". |
| Payscale | Payscale has retired its public salary pages; the Jordan pages now return "page retired". |
| Paylab Jordan | The Jordan pages say Paylab is still collecting data and show no salary figures. |
| Glassdoor | Used only for professors (source 7); its other Jordan pages ask for a human check and could not be collected. |
| Salary Explorer | The site is offline (the domain is for sale). |

## Limits

- Bayt.com and Levels.fyi figures are self-reported by employees, not audited payroll data.
- The Department of Statistics figures are averages for large occupation groups, not single jobs.
- The engineers' scale is a minimum set in 2008 and is not always applied in practice.
- The public university scale dates from 2002 and has been amended since, so it is a floor. Private universities usually pay more.
- The data should be refreshed about once a year by updating `jordan_salaries.json` and this page.
