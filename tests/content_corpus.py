"""Hand-written calibration corpus for the content gate (original texts, no copied material)."""

DOCUMENTS = {
"pan_card": """INCOME TAX DEPARTMENT
GOVT. OF INDIA
Permanent Account Number
ABCPK1234F
Name
RAHUL KUMAR SHARMA
Father's Name
SURESH SHARMA
Date of Birth
15/08/1990
Signature""",

"aadhaar": """Government of India
Rahul Kumar Sharma
DOB: 15/08/1990
Male
2345 6789 0123
VID : 9123 4567 8901 2345
Aadhaar - Aam Admi ka Adhikar""",

"voter_id": """ELECTION COMMISSION OF INDIA
ELECTORS PHOTO IDENTITY CARD
ABC1234567
Elector's Name : Rahul Sharma
Father's Name : Suresh Sharma
Sex : Male
Date of Birth : 15/08/1990""",

"bank_statement": """State Bank of India
Statement of Account
Account Number : 30123456789
IFSC : SBIN0001234
Account Holder : Rahul Kumar Sharma
Statement Period : 01-04-2024 to 30-06-2024
Opening Balance : 10,000.00
Txn Date | Value Date | Narration | Withdrawal | Deposit | Balance
01-04-2024 | 01-04-2024 | UPI/CR/4011/Rent | | 25,000.00 | 35,000.00
03-04-2024 | 03-04-2024 | ATM WDL 4412 | 5,000.00 | | 30,000.00
09-04-2024 | 09-04-2024 | NEFT/ACME LTD/SALARY | | 70,000.00 | 1,00,000.00
15-04-2024 | 15-04-2024 | POS 5541 SUPERMART | 2,310.50 | | 97,689.50
Closing Balance : 97,689.50""",

"salary_slip": """ACME Pvt Ltd
Salary Slip for the month of March 2024
Employee ID : E1042
Employee Name : Rahul Sharma
Designation : Software Engineer
Department : Engineering
Date of Joining : 01/07/2019
Earnings | Amount
Basic Pay | 50,000
HRA | 20,000
Special Allowance | 12,000
Deductions | Amount
Provident Fund | 6,000
Professional Tax | 200
TDS | 4,500
Gross Salary 82,000
Net Pay 71,300""",

"invoice": """TAX INVOICE
Invoice No : INV/2024/0415
Invoice Date : 15/04/2024
GSTIN : 27ABCDE1234F1Z5
Bill To : Sharma Traders, Pune
Description | HSN | Qty | Rate | Amount
Office chairs | 9401 | 10 | 4,500.00 | 45,000.00
Delivery | 9965 | 1 | 1,500.00 | 1,500.00
Subtotal 46,500.00
CGST 9% 4,185.00
SGST 9% 4,185.00
Total Amount Payable 54,870.00
Authorised Signatory""",

"rent_agreement": """RENT AGREEMENT
This Agreement of Rent is made at Pune on this 1st day of April 2024 between Mr. Anil Joshi, hereinafter called the LESSOR, and Mr. Rahul Sharma, hereinafter called the LESSEE.
WHEREAS the Lessor is the lawful owner of the flat bearing No. 402, Sunrise Apartments, Baner, Pune, and has agreed to let the same to the Lessee on the terms and conditions set out below.
1. The tenancy shall commence on 1st April 2024 for a period of eleven months.
2. The Lessee shall pay monthly rent of Rs. 25,000 on or before the 5th day of each month.
3. The Lessee has paid a refundable security deposit of Rs. 75,000 to the Lessor.
4. Either party may terminate this Agreement by giving one month's written notice.
IN WITNESS WHEREOF the parties have signed this Agreement on the date first written above.
Lessor: ____________    Lessee: ____________
Witness 1: ____________    Witness 2: ____________""",

"offer_letter": """ACME Pvt Ltd
Ref: HR/OFF/2024/118
Date: 10 March 2024
Dear Mr. Rahul Sharma,
Subject: Offer of employment
We are pleased to offer you the position of Software Engineer in our Engineering department. Your annual CTC will be Rs. 12,00,000 as detailed in Annexure A. Your date of joining will be 1 April 2024 and you will be on probation for six months.
Please sign and return a copy of this letter as your acceptance of the offer.
Yours sincerely,
Priya Nair
HR Manager""",

"experience_certificate": """TO WHOM IT MAY CONCERN
This is to certify that Mr. Rahul Sharma (Employee ID E1042) was employed with ACME Pvt Ltd as a Software Engineer from 01/07/2019 to 31/03/2024. During this period his conduct was good.
We wish him all the best in his future endeavours.
For ACME Pvt Ltd
Authorised Signatory
Date: 05/04/2024""",

"application_form": """APPLICATION FOR SAVINGS ACCOUNT
Applicant Name : ____________
Father's / Husband's Name : ____________
Date of Birth : ____ / ____ / ______
Gender : Male / Female / Other
PAN : __________  Aadhaar No : ____________
Residential Address : ______________________
Mobile : __________  Email : __________
Nominee Name : __________  Relationship : ______
Declaration: I hereby declare that the information given above is true and correct.
Signature of Applicant                Date""",

"electricity_bill": """MAHAVITARAN ELECTRICITY BILL
Consumer No : 170012345678
Consumer Name : Rahul Sharma
Billing Period : 01/03/2024 - 31/03/2024
Meter No : 8844512
Previous Reading : 4,210
Current Reading : 4,388
Units Consumed : 178
Energy Charges 1,102.40
Fixed Charges 120.00
Total Amount Due : 1,350.00
Due Date : 20/04/2024""",

"itr_ack": """INCOME TAX RETURN ACKNOWLEDGEMENT
Assessment Year : 2024-25
PAN : ABCPK1234F
Name : RAHUL KUMAR SHARMA
Form Number : ITR-1
Filing Date : 28/07/2024
Acknowledgement Number : 123456781280724
Total Income : 12,00,000
Tax Payable : 1,10,000
Refund : 0""",

"marksheet": """MAHARASHTRA STATE BOARD
STATEMENT OF MARKS
Seat No : A123456   Name : Rahul Sharma
Subject | Max Marks | Marks Obtained | Grade
Mathematics | 100 | 91 | A1
Physics | 100 | 84 | A2
Chemistry | 100 | 88 | A2
Total | 300 | 263
Result : PASS    Percentage : 87.67""",

"receipt": """PAYMENT RECEIPT
Receipt No : 5521
Date : 12/04/2024
Received from Rahul Sharma a sum of Rs. 5,000/- towards tuition fee for April 2024.
Payment mode : UPI    Transaction ID : 440122334455
Authorised Signatory""",

"markdown_table_only": """| Date | Description | Debit | Credit | Balance |
| --- | --- | --- | --- | --- |
| 01/04/2024 | Opening | | | 10,000.00 |
| 05/04/2024 | Rent | 8,000.00 | | 2,000.00 |
| 10/04/2024 | Salary | | 50,000.00 | 52,000.00 |""",
}

ARTICLES = {
"encyclopedia": """The Industrial Revolution was a period of major economic and social change that began in Britain in the second half of the eighteenth century and later spread to other parts of the world. Before it, most people lived in rural communities and produced goods by hand in small workshops or at home. The introduction of steam power, mechanised textile manufacturing and new methods of iron production transformed this way of life. Historians generally argue that several factors came together to make Britain the birthplace of industrialisation, including abundant coal, a growing population, and a strong financial system. However, the benefits of industrial growth were not shared equally, and many workers faced long hours and dangerous conditions in the new factories. Over time, reforms gradually improved these conditions, although the social consequences of rapid urbanisation continued to shape political debate for generations.""",

"chapter_summary": """Chapter 3 Summary
In this chapter, the author explores how habits form and why they are so difficult to change. She begins by describing a series of experiments in which participants were asked to repeat simple tasks, and she explains that the brain gradually shifts these tasks from conscious effort to automatic routine. The author argues that every habit follows a loop of cue, routine and reward, and that understanding this loop is the key to change. In the second half of the chapter she discusses several case studies, including a manager who transformed his team and an athlete who overcame a long slump. The chapter concludes with a reminder that small, consistent changes matter more than dramatic ones, and it sets up the themes of willpower and community that the next chapter develops.""",

"news_article": """NEW DELHI: The government on Tuesday announced a new scheme to support small exporters, saying it would ease access to credit and reduce paperwork. Speaking to reporters after a cabinet meeting, the commerce minister said the move was aimed at helping thousands of businesses that have struggled with rising shipping costs. Industry groups welcomed the announcement but said the details would matter. "We have been asking for this for a long time," said one trade body representative, adding that smaller firms often lack the resources to navigate complex rules. Opposition leaders criticised the plan as too little, too late. Economists said it was too early to judge the impact, although they expect the policy to be discussed widely in the coming weeks.""",

"blog_post": """I have been thinking a lot lately about why I stopped using social media, and I wanted to write down what I learned. When I first deleted the apps, I honestly felt anxious. I kept reaching for my phone out of habit, and I was surprised by how often I did it. After a couple of weeks, though, something changed. I started reading books again, I went on long walks, and I noticed that my mind felt calmer. Of course, it is not for everyone, and I do not think you should quit if it works for you. But if you feel like your attention is being pulled in too many directions, you might want to try a short break and see how you feel.""",

"academic_abstract": """Abstract. This paper examines the relationship between urban green space and mental health outcomes in rapidly growing cities. Using survey data collected from several thousand residents, the study finds that access to parks is associated with lower reported stress, although the effect varies across income groups. The authors argue that existing planning policies underestimate the importance of neighbourhood-level access. Introduction. A growing body of literature suggests that the built environment influences wellbeing. In this study, we build on earlier work by considering how access, quality and perceived safety interact. We conclude that policymakers should treat green space as essential infrastructure rather than an amenity.""",

"fiction": """The rain had not stopped for three days, and Mara felt the old house groaning around her as she climbed the stairs. She had told herself she would not come back here, yet she found herself standing in the doorway of her mother's room, staring at the dusty window. Something moved behind the curtain. She held her breath and stepped forward, her heart beating hard, and then she saw it was only the wind. He would have laughed at her, she thought, and the memory made her smile and ache at the same time.""",

"book_review": """This novel is a thoughtful and often moving exploration of memory and family. The author writes with real warmth, and the characters feel believable even when they make frustrating choices. While the plot moves slowly in the middle chapters, the ending is satisfying and earns its emotional weight. Readers who enjoy quiet, character-driven stories will probably love it, although those who prefer fast pacing may find it a little patient. Overall, I would recommend it, especially to anyone interested in stories about how families change over time.""",

"article_about_pan": """How to apply for a PAN card online. The Permanent Account Number, commonly known as PAN, is a ten character identifier issued by the Income Tax Department of India. Many people wonder whether they really need one, and the answer is that you will need a PAN for most financial activities, such as opening a bank account or filing returns. In this article we will explain the process step by step. First, you should visit the official portal and choose the application type. Then you can fill in your details, including your name and date of birth, and upload the required documents. Finally, you will pay the fee and receive an acknowledgement. Most applicants receive their card within a few weeks, but it can take longer in some cases.""",

"article_about_bank_statements": """Understanding your bank statement is an important skill that many people overlook. A bank statement is a summary of the transactions in your account over a period, and it usually shows deposits, withdrawals and the running balance. Reading it carefully can help you notice mistakes, spot unauthorised charges and understand where your money goes each month. Experts recommend that you review your statement at least once a month and compare it with your own records. If you find something unfamiliar, you should contact the bank promptly. In addition, keeping old statements can be useful when you apply for a loan, because lenders often ask for several months of records.""",

"essay_short": """Success is not final and failure is not fatal. What matters most is the courage to continue, and the people who keep trying are the ones who eventually find their way. We should remember that every great achievement began as a small step, and that patience and persistence are more valuable than talent alone.""",

"history_text_long": " ".join(["The empire expanded across the region during the following decades, and its rulers built roads, forts and "
    "markets that connected distant provinces. Trade flourished, although taxes were often heavy, and scholars have debated "
    "whether the benefits outweighed the costs for ordinary people. Over time, internal rivalries weakened the state, and "
    "neighbouring powers took advantage of its decline."] * 8),
}
