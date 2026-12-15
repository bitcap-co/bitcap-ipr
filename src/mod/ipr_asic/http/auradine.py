import json
import logging
from typing import Literal, final, override

import httpx
from pydantic import ValidationError

from mod.ipr_asic.errors import (
    APIError,
    APIInvalidResponse,
    AuthenticationError,
    FailedConnectionError,
)
from mod.ipr_asic.protocol.http import BaseHTTPClient
from mod.ipr_asic.schemas.auradine import (
    LED,
    CGMinerResponse,
    IPReport,
    LogConfig,
    MinerNetworkConfig,
    MinerPasswdConfig,
    Mode,
    ModeResponse,
    NetworkInfo,
    Pool,
    Summary,
)
from mod.ipr_asic.schemas.cgminer import BaseCGMinerResponse, Version
from mod.ipr_asic.schemas.models import (
    APIObject,
    BlinkStatus,
    ContentResponse,
    MinerPoolConfig,
    PoolConfigModel,
)
from mod.ipr_asic.settings import get_auth_list, set_alt_auth

logger = logging.getLogger(__name__)


@final
class AuradineHTTPClient(BaseHTTPClient):
    def __init__(
        self,
        ip: str,
        port: int = 8080,
        alt_pwd: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(ip, port, transport=transport)

        self.username: str = "admin"
        if alt_pwd:
            set_alt_auth("auradine", alt_pwd)
        self.passwds: list[str] = get_auth_list("auradine")

        self.command_path: str = "{command}"
        self.token: str | None = None

    def _unmarshal_response(self, data: APIObject) -> BaseCGMinerResponse:
        try:
            return BaseCGMinerResponse.model_validate(obj=data, by_alias=True)
        except ValidationError as e:
            logger.error(f"{self.__repr__()} : {APIInvalidResponse(reason=str(e))!s}")
            raise APIInvalidResponse

    def _validate_response(self, data: APIObject) -> CGMinerResponse:
        try:
            resobj = CGMinerResponse.model_validate(obj=data, by_alias=True)
        except ValidationError as e:
            logger.error(f"{self.__repr__()} : {APIInvalidResponse(reason=str(e))!s}")
            raise APIInvalidResponse
        else:
            err = resobj.error()
            if err:
                logger.error(f"{self.__repr__()} : {APIError(err)!s}")
                raise APIError("Command failed!")
            return resobj

    async def _authenticate_session(self) -> None:
        self.authed = False

        for pwd in self.passwds:
            if not pwd:
                continue

            payload = {
                "command": "token",
                "user": self.username,
                "password": pwd,
            }

            try:
                async with self._new_client() as client:
                    resp = await client.post(self.base_url + "login", json=payload)
                    _ = resp.raise_for_status()

                valid = self._validate_response(resp.json())
            except (httpx.ConnectError, httpx.TimeoutException):
                raise FailedConnectionError("Failed to connect or timeout occurred")
            except (
                httpx.HTTPError,
                json.JSONDecodeError,
                APIError,
            ):
                continue

            if not valid.token or len(valid.token) != 1:
                continue

            session_cookie = resp.cookies.get("session-name")
            if not session_cookie:
                continue

            self.cookies = f"session-name={session_cookie}"
            self.authed = True
            return

        raise AuthenticationError("Failed to authenticate")

    @override
    async def authenticate(self) -> None:
        for pwd in self.passwds:
            if not pwd:
                continue
            data = f'{{"command":"token","user":"{self.username}","password":"{pwd}"}}'
            try:
                async with self._new_client() as client:
                    resp = await client.post(self.base_url + "token", data=data)
                    _ = resp.raise_for_status()
            except (httpx.ConnectError, httpx.TimeoutException):
                raise FailedConnectionError("Failed to connect or timeout occurred")
            except httpx.HTTPError:
                continue
            else:
                if resp.status_code == 200:
                    try:
                        resobj = resp.json()
                        valid = self._validate_response(resobj)
                    except (
                        json.JSONDecodeError,
                        APIError,
                    ):
                        break
                    else:
                        if not valid.token or len(valid.token) != 1:
                            continue
                        self.authed = True
                        self.pwd = pwd
                        self.token = valid.token[0].token
                        break
        if not self.authed:
            raise AuthenticationError("Failed to authenticate")

    @override
    async def hostname(self) -> str:
        resp = await self.get_system_info()
        return resp.hostname

    @override
    async def mac_address(self) -> str:
        resp = await self.get_system_info()
        return resp.mac

    async def get_version_info(self) -> tuple[str, Version]:
        resp = await self.send_command("GET", command="version")
        resobj = self._unmarshal_response(resp)
        api_version = resobj.status[0].description
        if not isinstance(resobj.version, list) or len(resobj.version) != 1:
            raise APIInvalidResponse
        else:
            return api_version, resobj.version[0]

    async def get_system_info(self) -> IPReport:
        resp = await self.send_command("GET", command="ipreport2")
        valid = self._validate_response(resp)
        if not isinstance(valid.ip_report, list) or len(valid.ip_report) != 1:
            raise APIInvalidResponse
        else:
            return valid.ip_report[0]

    async def get_network_info(self) -> NetworkInfo:
        resp = await self.send_command("GET", command="network")
        valid = self._validate_response(resp)
        if not isinstance(valid.network, list) or len(valid.network) != 1:
            raise APIInvalidResponse
        else:
            return valid.network[0]

    async def summary(self) -> Summary:
        resp = await self.send_command("GET", command="summary")
        valid = self._validate_response(resp)
        if not isinstance(valid.summary, list) or len(valid.summary) != 1:
            raise APIInvalidResponse
        else:
            return valid.summary[0]

    @override
    async def get_miner_log(self) -> ContentResponse:
        orig_base_url = self.base_url
        orig_authed = self.authed
        orig_cookies = self.cookies
        orig_token = self.token
        # enter temporary port 80 session to properly get logs
        try:
            self.base_url = f"http://{self.ip}:80/"
            self.authed = False
            self.cookies = None
            self.token = None

            await self._authenticate_session()

            resp = await self.send_command(
                "POST",
                command="log",
                payload=LogConfig().model_dump(mode="json"),
            )
            return ContentResponse.model_validate(obj=resp)
        except ValidationError as e:
            logger.error(f"{self.__repr__()} : {APIInvalidResponse(reason=str(e))!s}")
            raise APIInvalidResponse
        finally:
            self.base_url = orig_base_url
            self.authed = orig_authed
            self.cookies = orig_cookies
            self.token = orig_token

    async def get_miner_conf(self) -> ModeResponse:
        resp = await self.send_command("GET", command="mode")
        valid = self._validate_response(resp)
        if not isinstance(valid.mode, list) or len(valid.mode) != 1:
            raise APIInvalidResponse
        else:
            return valid.mode[0]

    async def set_miner_conf(self, conf: APIObject) -> APIObject:
        try:
            mode = Mode.model_validate(conf)
        except ValidationError:
            raise APIError("Invalid Mode")
        else:
            resp = await self.send_command(
                "POST",
                command="mode",
                payload=mode.model_dump(by_alias=True, exclude_none=True),
            )
            valid = self._validate_response(resp)
            if not isinstance(valid.mode, list) or len(valid.mode) != 1:
                raise APIInvalidResponse
            return valid.mode[0].model_dump()

    async def pools(self) -> list[Pool]:
        resp = await self.send_command("GET", command="pools")
        valid = self._validate_response(resp)
        if valid.pools is None:
            raise APIInvalidResponse
        else:
            return valid.pools

    async def get_pool_conf(self) -> PoolConfigModel:
        pools = await self.pools()
        pool_conf: list[MinerPoolConfig] = []
        for pool in pools:
            pool_conf.append(
                MinerPoolConfig(url=pool.url, user=pool.user, pwd=pool.passwd)
            )
        return PoolConfigModel(pool_conf)

    async def get_whitelisted_pools(self) -> APIObject:
        resp = await self.send_command("GET", command="whitelistpools")
        valid = self._validate_response(resp)
        if (
            not isinstance(valid.whitelist_pools, list)
            or len(valid.whitelist_pools) != 1
        ):
            raise APIInvalidResponse
        else:
            return valid.whitelist_pools[0].model_dump()

    async def get_miner_status(self) -> APIObject:
        resp = await self.send_command("GET", command="led")
        valid = self._validate_response(resp)
        if not isinstance(valid.led, list) or len(valid.led) != 1:
            raise APIInvalidResponse
        else:
            return valid.led[0].model_dump(by_alias=True, exclude_none=True)

    async def get_blink_status(self) -> BlinkStatus:
        resp = await self.send_command("GET", command="led")
        valid = self._validate_response(resp)
        if not isinstance(valid.led, list) or len(valid.led) != 1:
            raise APIInvalidResponse
        else:
            blink = BlinkStatus(
                blink=valid.led[0].code == 3
                or (valid.led[0].led1 == 4 and valid.led[0].led2 == 4)
            )
            return blink

    @override
    async def blink(
        self,
        enabled: bool,
    ) -> APIObject:
        led = LED(
            code=3 if enabled else 2,
        )
        resp = await self.send_command(
            "POST", command="led", payload=led.model_dump(exclude_none=True)
        )
        _ = self._validate_response(resp)
        return resp

    async def set_led(
        self, led1: int, led2: int, msg: str, code: int = 102
    ) -> APIObject:
        led = LED(code=code, led1=led1, led2=led2, msg=msg)
        resp = await self.send_command("POST", command="led", payload=led.model_dump())
        _ = self._validate_response(resp)
        return resp

    async def set_miner_mode(self, mode: Literal["on", "off"] = "on") -> APIObject:
        conf = {"sleep": mode}
        return await self.set_miner_conf(conf)

    @override
    async def start(self) -> APIObject:
        return await self.set_miner_mode(mode="off")

    @override
    async def stop(self) -> APIObject:
        return await self.set_miner_mode(mode="on")

    @override
    async def restart(self) -> APIObject:
        return await self.send_command(
            "POST",
            command="restart",
            payload={"command": "restart", "parameter": "gcminer"},
        )

    @override
    async def reboot(self) -> APIObject:
        return await self.send_command(
            "POST", command="restart", payload={"command": "restart"}
        )

    @override
    async def reset_firmware(self) -> APIObject:
        return await self.send_command("POST", command="factory-reset")

    @override
    async def update_passwd(self, old_passwd: str, new_passwd: str) -> APIObject:
        pw_conf = MinerPasswdConfig(user=self.username, old=old_passwd, new=new_passwd)
        resp = await self.send_command(
            "POST", command="password", payload=pw_conf.model_dump()
        )
        _ = self._validate_response(resp)
        return resp

    @override
    async def update_pool_conf(
        self, urls: list[str], users: list[str], passwds: list[str]
    ) -> APIObject:
        if len(urls) != 3 or len(users) != 3 or len(passwds) != 3:
            raise APIError("Invalid length of arguments")

        pool_conf: list[dict[str, str]] = []
        for i in range(len(urls)):
            if not len(urls[i]) and not len(users[i]):
                continue
            pool_conf.append(
                MinerPoolConfig(url=urls[i], user=users[i], pwd=passwds[i]).model_dump(
                    by_alias=True
                )
            )
        pools = {"command": "updatepools", "pools": pool_conf}
        resp = await self.send_command("POST", command="updatepools", payload=pools)
        valid = self._validate_response(resp)
        if not isinstance(valid.update_pools, list) or len(valid.update_pools) != 1:
            raise APIInvalidResponse
        return resp

    @override
    async def update_network_conf(
        self,
        dhcp: bool = True,
        hostname: str = "",
        ip: str | None = None,
        mask: str | None = None,
        gateway: str | None = None,
        dns: list[str] | None = None,
    ) -> APIObject:
        if dhcp:
            net_config = MinerNetworkConfig(
                protocol="dhcp",
                dns=",".join(dns) if dns is not None else None,
                hostname=hostname if hostname else None,
            )
        else:
            net_config = MinerNetworkConfig(
                protocol="static",
                ip=ip,
                mask=mask,
                gateway=gateway,
                dns=",".join(dns) if dns is not None else None,
                hostname=hostname if hostname else None,
            )
        resp = await self.send_command(
            "POST",
            command="network",
            payload=net_config.model_dump(mode="json", exclude_none=True),
        )
        _ = self._validate_response(resp)
        return resp
