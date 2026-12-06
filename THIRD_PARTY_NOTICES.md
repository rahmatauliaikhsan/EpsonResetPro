# Third-party notices

EpsonResetPro is licensed **AGPL-3.0-or-later**. It includes or adapts code
from the following projects.

## reinkpy

- Source: https://codeberg.org/atufi/reinkpy
- Vendored in `vendor/reinkpy/`
- License: GNU AGPL-3.0-or-later (see `vendor/reinkpy_LICENSE.txt`)
- Copyright: Daniel Gerber and contributors

## padzero

- Source: https://github.com/Damnitbran/padzero
- Used as reference for Windows `GUID_DEVINTERFACE_USBPRINT` enumeration and
  the usbprint read/write transport.
- License: GNU AGPL-3.0

## ez-reset

- Source: https://github.com/CiRIP/ez-reset
- Used as reference for `CreateFileW` flags / `IOCTL_USBPRINT_SOFT_RESET`
  handling in the usbprint transport.
- License: GNU AGPL-3.0

`ez-reset` incorporates Win32 structure/constant definitions from
**pywinusb**, which is distributed under the BSD 3-Clause license:

```
Copyright (c) 2008-2012, RENE F. AGUIRRE
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

 * Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.
 * Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.
 * Neither the name of the pywinusb nor the names of its contributors may be
   used to endorse or promote products derived from this software without
   specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```
