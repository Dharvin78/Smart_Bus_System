# 🚌 Smart Bus Management System

**An Intelligent Web-Based Platform for Tour Bus Booking, Fleet Management, Payment Processing and Business Analytics**

## 📌 Project Overview

The **Smart Bus Management System** is a web-based application designed to modernise and streamline tour bus rental and management operations.

The system provides an integrated platform for customers to make bus bookings, administrators to manage reservations, drivers to monitor their assigned trips, and business owners to oversee operational activities.

Unlike traditional bus booking platforms, this system incorporates Artificial Intelligence (AI) and Machine Learning (ML) capabilities to support business decision-making, analyse operational data and assist with predictive maintenance.

The project aims to improve operational efficiency, reduce manual administrative work, enhance customer experience and provide data-driven insights for better business management.

## 🎯 Project Objectives

1. To develop a web-based application Smart Bus Management System for bus charter operations that allow owners and admins to manage the business revenue, maintenance vehicle and river record and track vehicle maintenance and fuel consumption.
2. To develop a web-based analytical dashboard that visualizes company revenue and vehicle maintenance data using graphical formats, and performs trend analysis to support data-driven decision-making.

## ✨ Key Features

### 1. User and Role Management
- User registration and authentication.
- Role-based access control.
- Dedicated dashboards for different user roles.
- Customer and driver profile management.
- Administrative account management.

### 2. Booking Management
- Online tour bus booking.
- Booking review and approval.
- Vehicle and driver assignment.
- Booking status tracking.
- Booking cancellation.
- Automatic cancellation when payment deadlines expire.
- Booking history and management.

### 3. Fleet Management
- Vehicle registration and management.
- Vehicle availability tracking.
- Vehicle assignment to bookings.
- Vehicle information and capacity management.
- Fleet operational status monitoring.

### 4. Driver Management
- Driver profile management.
- Driver assignment to bookings.
- Assigned trip monitoring.
- Driver schedules and calendar.
- Driver reviews and ratings.
- Maintenance assignment support.

### 5. Payment Management
- Payment record management.
- Multiple payment methods:
  - Credit Card
  - Debit Card
  - Online Banking
  - E-Wallet
  - Bank Transfer
- Payment status tracking.
- Payment deadline management.
- Cancellation charges and refund calculation.

### 6. Loyalty and Rewards Programme
- Customer loyalty points.
- Four membership tiers:
  - Bronze
  - Silver
  - Gold
  - Platinum
- Points-based redemption.
- Percentage-based booking discounts.
- Reward eligibility and expiry management.
- Automatic loyalty point calculation for completed and paid bookings.

### 7. AI-Powered Business Analytics
- Business performance analysis.
- Revenue and booking insights.
- Fleet availability analysis.
- Driver performance insights.
- Maintenance and fuel-related analysis.
- AI-generated business recommendations.
- Natural-language business queries.

**AI Technology:** Llama 3.1 8B through a locally hosted Ollama service.

### 8. Machine Learning and Predictive Maintenance
- Machine Learning integration.
- Predictive maintenance support.
- Analysis of relevant vehicle and maintenance data.
- Data-driven insights to support maintenance planning.

### 9. Helpdesk and Notifications
- Customer support through the helpdesk.
- AI-assisted responses.
- Booking-related notifications.
- System notifications and updates.

### 10. Other Management Modules
- Fuel management.
- Maintenance management.
- Customer reviews.
- Audit logging.
- System configuration.

## 👥 User Roles

The system supports four main user roles.

| Role | Responsibilities |
|---|---|
| Owner | Oversees business operations, analytics and system-wide management. |
| Admin | Manages bookings, customers, drivers, vehicles and operational activities. |
| Customer | Creates bookings, makes payments, manages cancellations and accesses loyalty rewards. |
| Driver | Views assigned trips, schedules and relevant vehicle information. |

Each role has access to features according to its assigned permissions.

## 🛠️ Technology Stack

| Category | Technology |
|---|---|
| Programming Language | Python |
| Backend Framework | Django |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| AI Model | Llama 3.1 8B |
| Local AI Runtime | Ollama |
| Machine Learning | Python-based ML components |
| Version Control | Git and GitHub |
| Development Environment | Visual Studio Code |

## 🏗️ Project Structure

The project follows a modular Django application architecture.

```text
Smart_Bus_System/
│
├── apps/
│   ├── accounts/
│   ├── customers/
│   ├── drivers/
│   ├── vehicles/
│   ├── bookings/
│   ├── payments/
│   ├── notifications/
│   ├── helpdesk/
│   ├── maintenance/
│   ├── fuel/
│   ├── audit/
│   ├── settings/
│   ├── loyalty/
│   └── ...
│
├── config/
│   └── Django project configuration
│
├── core/
│   └── Shared application components
│
├── ml_models/
│   └── Machine Learning models
│
├── media/
│   └── Uploaded media files
│
├── scripts/
│   └── Utility and management scripts
│
├── static/
│   └── CSS, JavaScript and static assets
│
├── templates/
│   └── Shared HTML templates
│
├── manage.py
├── mongodb.py
├── requirements.txt
├── .env.example
└── README.md
```

## ⚙️ Installation and Setup

Follow these instructions to run the project locally.

### Prerequisites

Ensure the following software is installed:

- Python 3.14 or compatible project-supported version.
- Git.
- Visual Studio Code (recommended).
- Ollama (for AI-powered features).

### Step 1: Clone the Repository

```bash
git clone https://github.com/Dharvin78/Smart_Bus_System.git
```

Navigate to the project directory:

```bash
cd Smart_Bus_System
```

### Step 2: Create a Virtual Environment

```bash
python -m venv venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.\venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
source venv/bin/activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Configure Environment Variables

Create a `.env` file in the project root directory.

Configure the required environment variables according to your local setup.

Do not upload your actual `.env` file or API credentials to GitHub.

### Step 5: Apply Database Migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

### Step 6: Create a Superuser

```bash
python manage.py createsuperuser
```

Follow the instructions to create an administrative account.

### Step 7: Run the Development Server

```bash
python manage.py runserver
```

Open your browser and navigate to:

```text
http://127.0.0.1:8000/
```

## 🤖 AI Integration – Llama 3.1

The system integrates **Llama 3.1 8B** through Ollama to provide AI-powered business analysis and assistance.

The model runs locally, allowing the application to communicate with the language model through an OpenAI-compatible API endpoint.

**Ollama API Configuration:**

```text
http://localhost:11434/v1
```

**Model:**

```text
llama3.1:latest
```

The AI component supports:

- Business performance interpretation.
- Revenue and booking analysis.
- Operational recommendations.
- Fleet and maintenance insights.
- Natural-language interaction.

The AI component is intended to support business decision-making rather than replace human administrative judgement.

## 🧪 Testing

Run Django's system checks:

```bash
python manage.py check
```

Run the automated test suite:

```bash
python manage.py test
```

These commands help identify configuration issues and verify application functionality.

## 🔐 Security Considerations

The system incorporates security practices such as:

- Authentication and authorisation.
- Role-based access control.
- User-specific data access restrictions.
- Server-side validation.
- Django's built-in security mechanisms.
- Protection of sensitive configuration through environment variables.

**Important:** Never commit database files containing real user information, secret keys, passwords or API credentials to a public repository.

## 🚀 Future Enhancements

Potential future improvements include:

- Enhanced predictive maintenance accuracy.
- More comprehensive machine learning evaluation.
- Advanced business intelligence dashboards.
- Improved mobile responsiveness.
- Integration with real payment gateway services.
- Advanced fleet optimisation and scheduling.
- Expanded reporting and data visualisation.

## 👨‍💻 Developer

**Dharvin**

Final Year Project (FYP)  
Smart Bus Management System

## 👨‍💻 Lecturer
INTI International College Penang
Supervisor: Miss Vasuky
Examiner: Miss Thirunageswari
Dean of (SOC): Miss Usha

GitHub: [@Dharvin78](https://github.com/Dharvin78)

## 📄 License

This project was developed as an academic Final Year Project. Please contact the repository owner before redistributing or using the project for commercial purposes.
 
---

⭐ If you find this project interesting, consider giving the repository a star!

**Repository:** https://github.com/Dharvin78/Smart_Bus_System
