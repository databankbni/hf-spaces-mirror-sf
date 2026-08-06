const express = require('express');
const cors = require('cors');
const { spawn } = require('child_process');
const path = require('path');
require('dotenv').config();

const app = express();
const PORT = process.env.PORT || 3001; // Default to 3001 for standalone

app.use(cors());
app.use(express.json());

// Health check
app.get('/health', (req, res) => {
    res.status(200).json({ status: 'OK', service: 'Job Search API' });
});

/**
 * Job Search Endpoint
 * GET /api/search?query=...&location=...
 */
app.get('/api/search', (req, res) => {
    const { query, location, exp, sal, shift } = req.query;

    if (!query) {
        return res.status(400).json({ success: false, error: 'Query is required' });
    }

    // Determine python command (python3 on Render/Linux, python on Windows)
    const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';
    const scriptPath = path.join(__dirname, 'scraper.py');

    console.log(`Searching for: ${query} in ${location} | Exp: ${exp} | Sal: ${sal} | Shift: ${shift}`);
    
    const pythonProcess = spawn(pythonCmd, [scriptPath, query, location || '', exp || '', sal || '', shift || '']);
    
    let resultData = '';
    let errorData = '';

    pythonProcess.stdout.on('data', (data) => {
        resultData += data.toString();
    });

    pythonProcess.stderr.on('data', (data) => {
        errorData += data.toString();
    });

    pythonProcess.on('close', (code) => {
        if (code !== 0) {
            console.error(`Scraper error (code ${code}): ${errorData}`);
            return res.status(500).json({ success: false, error: 'Scraper failed', details: errorData });
        }

        try {
            const jobs = JSON.parse(resultData);
            res.status(200).json({
                success: true,
                count: jobs.length,
                data: jobs,
                timestamp: new Date().toISOString()
            });
        } catch (e) {
            res.status(500).json({ success: false, error: 'Failed to parse results' });
        }
    });
});

app.listen(PORT, '0.0.0.0', () => {
    console.log(`Job Search API running on port ${PORT}`);
});
