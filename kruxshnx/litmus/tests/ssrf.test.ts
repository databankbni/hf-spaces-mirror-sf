import { describe, expect, it } from 'vitest';

import { isPrivateIp, isProbablyPrivateHost } from '@/lib/testing/ssrf';

describe('isPrivateIp', () => {
  it('flags private / loopback / link-local / reserved IPv4', () => {
    for (const ip of [
      '127.0.0.1',
      '10.1.2.3',
      '192.168.0.1',
      '172.16.5.5',
      '172.31.255.255',
      '169.254.169.254', // cloud metadata
      '100.64.0.1', // CGNAT
      '0.0.0.0',
      '224.0.0.1', // multicast
      '255.255.255.255',
    ]) {
      expect(isPrivateIp(ip), ip).toBe(true);
    }
  });

  it('allows genuinely public IPv4', () => {
    for (const ip of ['8.8.8.8', '1.1.1.1', '93.184.216.34', '172.15.0.1', '172.32.0.1']) {
      expect(isPrivateIp(ip), ip).toBe(false);
    }
  });

  it('flags private IPv6 and IPv4-mapped', () => {
    for (const ip of [
      '::1',
      'fe80::1',
      'fc00::1',
      'fd12:3456::1',
      '::ffff:127.0.0.1',
      '::ffff:10.0.0.1',
    ]) {
      expect(isPrivateIp(ip), ip).toBe(true);
    }
  });

  it('allows public IPv6', () => {
    expect(isPrivateIp('2606:4700:4700::1111')).toBe(false);
  });
});

describe('isProbablyPrivateHost', () => {
  it('blocks localhost, internal suffixes, and private IP literals', () => {
    for (const host of [
      'localhost',
      'foo.localhost',
      'db.internal',
      'printer.local',
      'metadata.google.internal',
      '127.0.0.1',
      '192.168.1.1',
      '169.254.169.254',
    ]) {
      expect(isProbablyPrivateHost(host), host).toBe(true);
    }
  });

  it('allows public hostnames', () => {
    for (const host of ['example.com', 'sub.example.org', '8.8.8.8']) {
      expect(isProbablyPrivateHost(host), host).toBe(false);
    }
  });
});
