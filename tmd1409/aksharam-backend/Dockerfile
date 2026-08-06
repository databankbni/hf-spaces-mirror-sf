FROM python:3.9

WORKDIR /code

COPY ./requirements.txt /code/requirements.txt

RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt

COPY . .

# હગિંગ ફેસ પોતે 7860 પોર્ટ આપે છે, એટલે આપણે uvicorn ને સીધું 7860 પર રન કરીશું
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]