const express = require('express');
const axios = require('axios');
const dns = require('dns').promises;
const app = express();
const PORT = 7860;

// App ko GET/POST dono requests aur JSON parhne ke qabil banayen (API Login ke liye zaroori)
app.use(express.urlencoded({ extended: true }));
app.use(express.json());

// Main Server ki IP
const MAIN_SERVER = "http://149.18.66.23:8080";

// Load Balancer Mapping
const LB_MAP = {
    "103.169.98.234": "lb1.hdsj.store",
    "149.18.66.26": "lb2.hdsj.store",
    "45.88.0.16": "lb3sj.hdsj.store",
    "92.60.79.43": "lb4.hdsj.store",
    "102.165.51.196": "lb5.hdsj.store",
    "94.26.105.4": "lb6.hdsj.store"
};

app.all('/*', async (req, res) => {
    try {
        let originalPath = req.path;
        let fullUrlWithParams = req.originalUrl; 

        // Pehchano ke request kis kism ki hai
        let isApi = originalPath.includes('.php') || originalPath.includes('.xml') || originalPath === '/' || originalPath === '';
        let isMedia = originalPath.startsWith('/live/') || originalPath.startsWith('/movie/') || originalPath.startsWith('/series/');
        let isMkvDownload = originalPath.endsWith('.mkv');

        // ==========================================
        // FEATURE 1: IPTV APP LOGIN & DATA (API)
        // ==========================================
        if (isApi || (!isMedia && !isMkvDownload)) {
            const targetUrl = MAIN_SERVER + fullUrlWithParams;
            
            const response = await axios({
                method: req.method,
                url: targetUrl,
                data: req.method !== 'GET' ? req.body : undefined,
                headers: {
                    'User-Agent': req.headers['user-agent'] || 'IPTVSmartersPro',
                    'X-Forwarded-For': req.headers['x-forwarded-for'] || req.socket.remoteAddress
                },
                responseType: 'arraybuffer', // Text ko modify karne ke liye buffer mein lena
                validateStatus: () => true
            });
            
            let contentType = response.headers['content-type'] || '';
            res.status(response.status);

            // Agar response JSON ya Text (M3U) hai, toh Raw IP ko Proxy URL se badlo
            if (contentType.includes('text') || contentType.includes('json') || contentType.includes('application/x-mpegurl')) {
                let textData = response.data.toString('utf8');
                let proxyHost = req.headers.host; // Hugging Face URL
                let proxyProto = req.headers['x-forwarded-proto'] || 'https';

                // Raw IPs ko hide karna taake app Insecure block na kare
                textData = textData.replace(/149\.18\.66\.28:8080/g, proxyHost);
                textData = textData.replace(/149\.18\.66\.28/g, proxyHost);

                // JSON ke andar server_info (URL/Port) ko fix karna
                try {
                    if (textData.trim().startsWith('{')) {
                        let obj = JSON.parse(textData);
                        if (obj && obj.server_info) {
                            obj.server_info.url = proxyHost;
                            obj.server_info.port = proxyProto === 'https' ? '443' : '80';
                            obj.server_info.server_protocol = proxyProto;
                            obj.server_info.https_port = proxyProto === 'https' ? '443' : '80';
                        }
                        textData = JSON.stringify(obj);
                    }
                } catch(e) {
                    console.error("JSON parse error during API rewrite:", e.message);
                }

                res.setHeader('Content-Type', contentType);
                return res.send(textData);
            } else {
                // Image/Logo ko direct bhej do
                res.setHeader('Content-Type', contentType);
                return res.send(response.data);
            }
        }

        // ==========================================
        // FEATURE 2: MEDIA STREAMING & DOWNLOADING
        // ==========================================
        let requestPath = originalPath;
        
        // Agar MKV (download) request hai toh hi usay MP4 mein badal kar server se mangenge
        if (isMkvDownload) {
            requestPath = originalPath.replace(/\.mkv$/i, '.mp4');
        }
        // NOTE: Streaming ke liye ab Auto-HLS force nahi hoga, kyonke wo Base64 links ko break kar deta hai.

        const targetUrl = MAIN_SERVER + requestPath;

        const response = await axios.get(targetUrl, {
            maxRedirects: 0, 
            validateStatus: status => status >= 200 && status < 400,
            headers: {
                'User-Agent': req.headers['user-agent'] || 'VLC/3.0.16',
                'X-Forwarded-For': req.headers['x-forwarded-for'] || req.socket.remoteAddress
            }
        });

        // Agar server ne XUI Encryption (Base64) wale Load Balancer par redirect kiya
        if (response.status === 302 && response.headers.location) {
            let locationUrl = new URL(response.headers.location);
            let hostToResolve = locationUrl.hostname;
            let pathname = locationUrl.pathname;
            let search = locationUrl.search;

            let ip = hostToResolve;
            
            // DNS Resolver: Agar host mein letters hain (jaise .cyou), toh uski hidden IP nikalo
            if (!hostToResolve.match(/^[0-9\.]+$/)) {
                try {
                    const lookup = await dns.lookup(hostToResolve);
                    ip = lookup.address;
                } catch (dnsErr) {
                    console.error("DNS Lookup Failed for:", hostToResolve);
                }
            }

            let domain = LB_MAP[ip];

            // Match milne par apne HDSJ domain par bhej do
            if (domain) {
                let finalUrl = `https://${domain}${pathname}${search}`;
                if (isMkvDownload) {
                    finalUrl += (search ? '&' : '?') + 'download=true'; // Cloudflare Download Trigger
                }
                return res.redirect(302, finalUrl);
            } else {
                // Fallback agar koi naya LB aaya jo list mein nahi
                let fallbackUrl = response.headers.location;
                if (isMkvDownload) {
                    fallbackUrl += (search ? '&' : '?') + 'download=true';
                }
                return res.redirect(302, fallbackUrl);
            }
        } else {
            // Direct stream (agar redirect nahi hua)
            return res.redirect(302, targetUrl);
        }

    } catch (error) {
        console.error("Proxy Error:", error.message);
        res.status(500).send("Proxy Server Error");
    }
});

app.listen(PORT, '0.0.0.0', () => {
    console.log(`Hugging Face SJ Proxy running on port ${PORT}`);
});
