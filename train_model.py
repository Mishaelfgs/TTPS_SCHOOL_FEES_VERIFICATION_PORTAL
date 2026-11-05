import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

print("Training receipt classification model...")

# Training dataset containing text typical of receipts vs random uploads
X_train = [
    "successful transfer amount 30000 beneficiary bank reference id 109282910 timestamp",
    "debit alert successful transfer session id nibss transaction approved",
    "account debited successfully mobile banking transfer ref gtbank",
    "this is a random photo of a meme or landscape dogs playing",
    "screenshot of my home screen settings wallpaper gallery",
    "whatsapp chat funny message conversation text selfie photo"
]
y_train = [1, 1, 1, 0, 0, 0] # 1 = Valid Receipt, 0 = Invalid/Random Image

# Build Machine Learning Pipeline
model = make_pipeline(
    TfidfVectorizer(ngram_range=(1, 2)),
    LogisticRegression()
)

# Train the model
model.fit(X_train, y_train)

# Save the trained model artifact
joblib.dump(model, "receipt_classifier.pkl")
print(">>> Success! Model saved as 'receipt_classifier.pkl'")