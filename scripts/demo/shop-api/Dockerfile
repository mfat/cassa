FROM busybox:1.37
RUN mkdir -p /www && echo '{"status":"ok","service":"shop-api","version":"2.4.1"}' > /www/health
EXPOSE 3000
CMD ["httpd", "-f", "-p", "3000", "-h", "/www"]
