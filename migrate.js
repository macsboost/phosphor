// One-time upgrade for pre-Wi-Fi-updater Phosphor builds. All data stays local.
// No command in this path erases the chip or writes below the VFS boundary.
const VFS = 0x200000, TABLE = 0x8000, NVS = 0x9000, APP = 0x10000;
const CHIPS = {'ESP32-C3':5,'ESP32-S3':9};
const encoder = new TextEncoder();
const digest = async bytes => new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
const hex = bytes => Array.from(bytes, x => x.toString(16).padStart(2,'0')).join('');
const equal = (a,b) => a.length === b.length && a.every((v,i) => v === b[i]);
const check = (ok,reason) => { if (!ok) throw Error(reason) };
const BACKUP_SIZE = 5 + 32 + VFS + 32;

async function backupFor(chip, device, bytes) {
  const backup = new Uint8Array(BACKUP_SIZE);
  backup.set(encoder.encode('PBU1'));
  backup[4] = CHIPS[chip];
  backup.set(device, 5);
  backup.set(bytes, 37);
  backup.set(await digest(backup.subarray(0, -32)), BACKUP_SIZE - 32);
  return backup;
}

async function unpack(backup, chip, device) {
  check(backup.length === BACKUP_SIZE && equal(backup.subarray(0,4), encoder.encode('PBU1')) &&
    equal(backup.subarray(-32), await digest(backup.subarray(0, -32))), 'Invalid or incomplete Phosphor recovery file.');
  check(backup[4] === CHIPS[chip] && equal(device, backup.subarray(5,37)), 'This recovery file belongs to a different board.');
  return backup.slice(37, -32);
}

// The 0.7.1 loader stops at the data length. Consume and check the final
// 16-byte SLIP digest that the Espressif stub sends for each READ_FLASH.
// MD5 here is the stub's transfer checksum. Release files use SHA-256.
async function readRegion(loader, md5, address, length, progress = () => {}) {
  const data = new Uint8Array(length);
  for (let i=0; i<length; i+=0x20000) {
    const n = Math.min(0x20000,length-i);
    const block = await loader.readFlash(address+i,n,(_,read) => progress((i+read)/length));
    const checksum = await loader.transport.read(5000);
    check(block.length === n && checksum.length === 16 && hex(checksum) === md5(block),
      'USB readback failed. Retry with a reliable cable or use the slower USB speed.');
    data.set(block,i);
  }
  return data;
}

async function getRelease(chip) {
  const name = chip === 'ESP32-C3' ? 'esp32c3.bin' : 'esp32s3.bin';
  async function get(path) {
    const response = await fetch('./'+path,{cache:'no-store',mode:'same-origin',redirect:'error'});
    check(response.ok,'Could not download the published firmware. Reload and try again.');
    return response;
  }
  const [release,hashes,binary] = await Promise.all([
    get('bridge-manifest.json'), get('firmware/SHA256SUMS'), get('firmware/'+name)
  ]);
  const {version,builds} = await release.json();
  const parts = builds.find(b => b.chipFamily === chip)?.parts;
  check(parts?.length === 1 && parts[0].offset === 0 && parts[0].path === 'firmware/'+name,
    'No matching Phosphor release for this board.');
  const expected = (await hashes.text()).trim().split(/\r?\n/).map(row => row.split(/\s+/)).find(([,file]) => file === name);
  const image = new Uint8Array(await binary.arrayBuffer());
  check(expected && hex(await digest(image)) === expected[0],'Published firmware checksum mismatch. Reload and try again.');
  return {version,image};
}

export async function prepare({loader,md5,preserve,backup,progress,release=getRelease}) {
  const chip = loader.chip.CHIP_NAME;
  check(Object.hasOwn(CHIPS,chip) && loader.IS_STUB && !loader.secureDownloadMode,
    'Use a Phosphor ESP32-C3 or ESP32-S3 with a standard, unencrypted flash layout.');
  const info = await loader.getSecurityInfo();
  check(info.chipId === CHIPS[chip] && !info.parsedFlags.SECURE_BOOT_EN && !info.parsedFlags.SECURE_DOWNLOAD_ENABLE &&
    info.flashCryptCnt === 0, 'Protected or incompatible flash. This board cannot use the migration tool.');
  const size = await loader.detectFlashSize();
  check(size && loader.flashSizeBytes(size) >= 2*VFS, 'At least 4 MiB of flash is required.');
  const mac = await loader.chip.readMac(loader);
  check(/^([a-f0-9]{2}:){5}[a-f0-9]{2}$/i.test(mac), 'Cannot read the board identity.');
  const device = await digest(encoder.encode('Phosphor '+mac.toLowerCase()));
  progress('Checking '+chip+' and published firmware…');
  const {version,image} = await release(chip);
  check(image.length === VFS*2 && [0,APP].every(base => image[base] === 233 && image[base+12] === CHIPS[chip]) &&
    [0xaa,0x50,1,0x83,0,0,0x20,0,0,0,0x20,0].every((v,i) => image[TABLE+96+i] === v),
    'Unsupported firmware layout.');
  const layout = await readRegion(loader,md5,TABLE,NVS-TABLE);
  check(equal(layout,image.subarray(TABLE,NVS)), 'This board does not use the Phosphor partition layout.');
  check(await loader.flashMd5sum(APP,VFS-APP) === md5(image.subarray(APP,VFS)),
    'The installed runtime differs from this release. No changes made.');
  // Only a transfer checksum leaves the NVS and PHY partitions. The backup
  // file contains no copy of the Wi-Fi password or USB pairing token.
  const settings = await loader.flashMd5sum(NVS,APP-NVS);
  check(/^[0-9a-f]{32}$/.test(settings),'Could not verify the settings partition.');
  const oldFs = backup ? await unpack(backup,chip,device) :
    await readRegion(loader,md5,VFS,VFS,f => progress('Reading existing firmware and show', f));
  progress('Checking the saved show and preparing the new filesystem…');
  // Even in recovery mode, only the verified release supplies executable files.
  const {filesystem,showSize} = await preserve(oldFs, image.slice(VFS));
  check(filesystem instanceof Uint8Array && filesystem.length === VFS, 'Invalid prepared filesystem.');
  const recovery = backup || await backupFor(chip,device,oldFs);
  const show = showSize ? Math.ceil(showSize/1024)+' KiB saved show' : 'no saved show';
  const label = chip+' · '+version+' · '+show;
  const filename = 'Phosphor-'+chip+'-'+hex(device.subarray(0,4))+'.pbu';
  let used = false;
  async function write(confirmedBackup) {
    check(!used && equal(recovery,confirmedBackup),'Check the recovery file before writing.');
    check(mac === await loader.chip.readMac(loader) && settings === await loader.flashMd5sum(NVS,APP-NVS),
      'The board or settings changed. Reconnect and start again.');
    used = true;
    progress('Updating the filesystem',0);
    await loader.writeFlash({
      fileArray:[{address:VFS,data:filesystem}], flashSize:'keep', flashMode:'keep', flashFreq:'keep',
      eraseAll:false, compress:true, reportProgress:(_,sent,total)=>progress('Updating the filesystem',sent/total)
    });
    const verify = await readRegion(loader,md5,VFS,VFS,f => progress('Verifying firmware and saved data',f));
    check(equal(verify,filesystem),'The written filesystem did not verify.');
    check(await loader.flashMd5sum(NVS,APP-NVS) === settings,'Could not confirm the original network settings.');
  }
  return {filename,label,recovery,write};
}

async function tools() {
  // Standalone, dependency-inlined releases pinned to their npm artifact bytes.
  const url = 'https://unpkg.com/esptool-js@0.7.1/bundle.js';
  const response = await fetch(url,{integrity:'sha384-R7M5x0+GwSLMKyW/eaOXTpGvndgm3YE4rrdo1TwLYsWwROlpwWUj8X/93NvYLfaH'});
  check(response.ok,'Failed to load the USB programmer.');
  const blob = URL.createObjectURL(new Blob([await response.arrayBuffer()],{type:'text/javascript'}));
  try {
    const loader = await import(blob);
    await new Promise((resolve,reject)=>{
      const script=document.createElement('script');
      script.crossOrigin='anonymous';
      script.src='https://unpkg.com/js-md5@0.8.3/build/md5.min.js';
      script.integrity='sha384-ILt8gOhk75alGAzsc1dulItalGlpuL7+y62K5+dZm+Yhl2V4JbK9h8kL2ipTvL0+';
      script.onload=resolve;script.onerror=reject;document.head.append(script);
    });
    const {preserve} = await import('./upgrade/preserve.js');
    return {...loader,md5:window.md5,preserve};
  } finally { URL.revokeObjectURL(blob) }
}

export async function bindUpgrade() {
  const $ = id => document.getElementById(id);
  const status = $('upgradeStatus'), meter = $('upgradeProgress');
  function progress(message, value) {
    status.classList.remove('warn');
    meter.hidden = value == null;
    if (!meter.hidden) meter.value = value;
    status.textContent = message + (meter.hidden ? '' : ' · '+Math.floor(100*value)+'%');
  }
  function warn(message) {
    progress(message);
    status.classList.add('warn');
  }
  let api;
  try {
    api = await tools();
    check(typeof api.md5 === 'function','Transfer library unavailable.');
  } catch {
    warn('Could not load the verified upgrade tools. Check your internet connection and reload.');
    return;
  }
  let loader, plan, saved, link;
  function reset() {
    plan = saved = null;
    $('checkBoard').disabled = $('slowUsb').disabled = $('recovery').disabled = false;
    $('newUpgrade').hidden = false;
    $('upgradeReady').hidden = $('manualBackup').hidden = true;
    $('writeUpgrade').disabled = true;
    if (link) URL.revokeObjectURL(link);
    link = null;
  }
  reset();
  progress('Ready to read a Phosphor board.');
  const unload = event => {event.preventDefault();event.returnValue=''};
  async function close(reboot) {
    if (loader) {
      if (reboot) try { await loader.after('hard_reset') } catch {}
      try { await loader.transport.disconnect() } catch {}
    }
    loader = null;
    window.removeEventListener('beforeunload',unload);
    reset();
  }
  async function verify(file) {
    check(file?.size === BACKUP_SIZE, 'Choose the complete .pbu file saved during this upgrade.');
    const bytes = new Uint8Array(await file.arrayBuffer());
    check(equal(plan.recovery, bytes), 'Choose the exact file saved during this upgrade.');
    saved = bytes;
    $('writeUpgrade').disabled = false;
    $('manualBackup').hidden = $('saveBackup').hidden = true;
    progress('Recovery file verified. Ready to upgrade.');
  }
  $('recovery').onchange = () => {
    $('checkBoard').textContent = $('recovery').files.length ? 'Check for recovery' : 'Check ESP32';
  };
  $('checkBoard').onclick = async () => {
    const recoveryFile = $('recovery').files[0];
    $('checkBoard').disabled = $('slowUsb').disabled = $('recovery').disabled = true;
    try {
      const port = await navigator.serial.requestPort();
      window.addEventListener('beforeunload',unload);
      progress('Connecting to the bootloader…');
      const transport = new api.Transport(port);
      loader = new api.ESPLoader({transport,baudrate:$('slowUsb').checked ? 115200 : 460800,
        serialOptions:{bufferSize:262144},terminal:{write(){},writeLine(){},clean(){}}});
      await loader.main();
      if (recoveryFile) check(recoveryFile.size === BACKUP_SIZE,'Invalid recovery file size.');
      const backup = recoveryFile && new Uint8Array(await recoveryFile.arrayBuffer());
      plan = await prepare({loader,md5:api.md5,preserve:api.preserve,backup,progress});
      $('newUpgrade').hidden = true;
      $('upgradeReady').hidden = false;
      $('summaryUpgrade').textContent = plan.label;
      $('saveBackup').hidden = !!backup;
      $('writeUpgrade').textContent = backup ? 'Recover from backup' : 'Install upgrade';
      if (backup) {
        saved = backup;
        $('writeUpgrade').disabled = false;
        warn('Recovery will replace any current playlist with the selected backup.');
      } else {
        progress('Save a private recovery file before writing. It can include messages and feed locations.');
      }
    } catch (e) {
      await close(true);
      warn(e.name==='NotFoundError'?'No USB port selected.':(e.message||'USB connection failed.')+' No changes written.');
    }
  };
  $('saveBackup').onclick = async () => {
    const blob = new Blob([plan.recovery],{type:'application/octet-stream'});
    if (typeof window.showSaveFilePicker==='function') {
      try {
        const handle = await window.showSaveFilePicker({suggestedName:plan.filename});
        const sink = await handle.createWritable();
        await sink.write(blob);
        await sink.close();
        await verify(await handle.getFile());
        return;
      } catch (e) {
        if (e.name==='AbortError') return;
      }
    }
    if (!link) link = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = link; a.download = plan.filename;
    document.body.append(a); a.click(); a.remove();
    $('manualBackup').hidden = false;
    $('manualFile').value = '';
    progress('Select the downloaded recovery file below to verify it.');
  };
  $('manualFile').onchange = async () => {
    try { await verify($('manualFile').files[0]) } catch (e) { warn(e.message) }
  };
  $('cancelUpgrade').onclick = async () => {
    await close(true);
    progress('Canceled. The board is unchanged.');
  };
  $('writeUpgrade').onclick = async () => {
    if (!plan || !saved) return;
    $('writeUpgrade').disabled = $('cancelUpgrade').disabled = true;
    try {
      await plan.write(saved);
      await close(true);
      $('recovery').value = '';
      $('checkBoard').textContent = 'Check ESP32';
      progress('Verified. Tap RESET if needed, then reopen the device controller. Wi-Fi settings are unchanged.');
    } catch (e) {
      await close(false);
      warn(e.message+' Keep the recovery file. Reconnect in bootloader mode and use Recover an interrupted upgrade.');
    } finally {
      $('cancelUpgrade').disabled = false;
    }
  };
}
