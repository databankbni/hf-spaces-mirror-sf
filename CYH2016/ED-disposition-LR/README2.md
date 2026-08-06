# ED Disposition Prediction Demo

Input: 18 structured variables + free-text chief complaint (CC).
CC is embedded by bert-base-chinese using CLS vector (768 dims).

Output: P(Admission=1) and class by threshold=0.3.
