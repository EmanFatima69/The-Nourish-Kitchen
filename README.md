🍽️ The Nourish Kitchen

Your Pocket Nutritionist

The Nourish Kitchen is a Python-based recipe and nutrition application that helps users discover recipes, explore their nutritional information, and analyze recipe data through interactive visualizations.

The application retrieves recipe information from the Spoonacular API and processes it through an ETL (Extract, Transform, Load) pipeline using Pandas and Pydantic. Validated records are stored in an SQLite database and synchronized with a CSV file for persistent data access and analysis.

---

✨ Features

- Recipe Search: Search for recipes using the Spoonacular API.
- Nutritional Information: View calories, protein, carbohydrates, and fats.
- ETL Pipeline: Extract, transform, validate, and load recipe data.
- Data Cleaning: Handle missing values, duplicates, and data types using Pandas.
- Data Validation: Validate recipe records using Pydantic models and field constraints.
- SQLite Database: Store and manage recipes persistently.
- CSV Synchronization: Maintain an ETL CSV dataset containing saved recipes while preventing duplicate records.
- Exploratory Data Analysis: Generate statistical summaries and explore nutritional relationships.
- Visual Analytics: Display calorie distributions, nutrition comparisons, and correlation heatmaps.
- Interactive Interface: Navigate between recipe search, stored recipes, statistical analysis, and visual charts using Streamlit.
- Input Checking and Duplicates: Invalid recipe names are refused, and existing recipes are not saved again.
- Rejected Records: Invalid records are saved in rejected.csv 

---

🛠️ Technologies Used

Technology| Purpose
Python| Core programming language
Streamlit| Interactive web application
Pandas| Data transformation and analysis
Pydantic| Data validation
Pydantic Settings| Application configuration
Requests| API communication
SQLite3| Database management
Matplotlib| Data visualization
Seaborn| Statistical visualizations
python-dotenv| Environment variable management

---

🔄 ETL Pipeline

The application follows an ETL workflow to process recipe data.

1. Extract

- Retrieves recipe information from the Spoonacular API.
- Uses API endpoints to search for recipes and retrieve detailed recipe information.
- Handles API responses and common errors, including authentication, quota, server, and network errors.
- Loads API configuration through Pydantic Settings and environment variables.

2. Transform

Pandas is used to prepare the extracted recipe data.

The transformation process includes:

- Handling missing values.
- Removing duplicate records.
- Cleaning and standardizing column values.
- Converting numeric columns into appropriate data types.
- Removing records with invalid or missing recipe titles.

3. Validate

Pydantic validates the transformed recipe records before they are stored.

The "RecipeModel" defines field types and constraints, such as:

- Recipe title must not be empty.
- Servings must be at least 1.
- Nutritional values cannot be negative.
- Recipe identifiers must be positive when provided.

Invalid records are rejected with validation errors rather than being accepted as valid recipe data.

### Duplicate Handling The ETL pipeline removes duplicate recipes during the data-cleaning stage.- **Recipes with Spoonacular IDs:** Duplicate records are identified using `spoonacular_id`. The last occurrence is retained.- **Recipes without Spoonacular IDs:** Duplicate records are identified using the recipe `title`. The last occurrence is retained.- **Missing ID column:** If the ID column is unavailable, duplicate detection uses recipe titles. This approach helps prevent duplicate records while preserving recipes that have different valid Spoonacular IDs.

4. Load

Validated records are stored in:

- SQLite ("recipes.db"): Persistent recipe storage.
- CSV ("etl_recipes.csv"): ETL dataset synchronized with saved database recipes.

Duplicate prevention is implemented using recipe identifiers so that repeated searches do not create duplicate records.

---

📊 Exploratory Data Analysis (EDA)

The application provides statistical and visual analysis of stored recipe data.

Available analysis includes:

- Calorie statistics and summaries.
- Calorie distribution analysis.
- Nutritional correlation heatmap.
- Macronutrient distribution.
- Comparisons of nutritional attributes.

Pandas is used to calculate statistics and prepare data for visualization.

---

📁 Project Structure

```
The-Nourish-Kitchen/
│
├── app.py
├── extraction.py
├── validation.py
├── database.py
├── etl_pipeline.py
├── settings.py
├── EDA.py
│
├── recipes.db
├── etl_recipes.csv
│
├── requirements.txt
├── README.md
├── .gitignore
└── .env.example
```


Main modules:
File
Description
app.py
Main Streamlit application
extraction.py
Spoonacular API extraction and error handling
validation.py
Pydantic recipe model and validation
database.py
SQLite operations and CSV loading/saving
etl_pipeline.py
ETL workflow and data transformation
settings.py
API and application configuration
EDA.py
Statistical analysis and visualizations

⚙️ Installation and Setup
1. Clone the repository
git clone https://github.com/EmanFatima69/The-Nourish-Kitchen
Navigate into the project directory:
cd The-Nourish-Kitchen

2. Create a virtual environment (optional)
python -m venv venv
Activate it on Windows:
venv\Scripts\activate

3. Install dependencies
pip install -r requirements.txt

4. Configure the Spoonacular API key
Obtain an API key from:
https://spoonacular.com/food-api
Create a .env file in the project directory:
SPOONACULAR_API_KEY=your_api_key_here
Replace the placeholder with your own API key.
The application also supports providing an API key through its recipe search interface, where available.
Important: Never upload your actual .env file or API key to GitHub.

5. Run the application
streamlit run app.py
The application will open in your browser.

🗄️ Data Storage
The project uses SQLite for persistent storage.
recipes.db stores validated recipe records.
etl_recipes.csv stores the synchronized ETL dataset.
Duplicate records are prevented using recipe identifiers.
CSV data can be reloaded for further processing and analysis.
The database is initialized automatically by the application.

🔐 Configuration and Security
API credentials are managed through environment variables and Pydantic Settings.
.env is excluded from version control through .gitignore.
A .env.example file can be shared to demonstrate the required configuration without exposing credentials.
Users should configure their own API keys before running the application.
For Streamlit Cloud deployment, configure the API key through the application's Secrets settings.

🚀 Deployment
The application can be deployed using Streamlit Community Cloud.
General deployment steps:
Push the project to GitHub.
Connect the GitHub repository to Streamlit Community Cloud.
Select app.py as the application entry point.
Configure SPOONACULAR_API_KEY in the application's Secrets settings.

Deploy the application.
🎯 Project Objectives
The main objectives of The Nourish Kitchen are:
To integrate an external API into a Python application.
To implement an ETL workflow using Pandas.
To validate structured data using Pydantic.
To manage persistent data using SQLite and CSV files.
To perform exploratory data analysis.
To present nutritional information through an interactive Streamlit interface.

👩‍💻 Project
Project Name: The Nourish Kitchen
Tagline: Your Pocket Nutritionist
Category: Python for Artificial Intelligence – ETL, Data Processing and Exploratory Data Analysis
