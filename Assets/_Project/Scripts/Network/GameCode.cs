using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;

namespace FreezeOrThrow.Networking
{
    public static class GameCode
    {
        public const int Length = 5;
        public const string Alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";

        const string FallbackAddress = "127.0.0.1";
        const int BitsPerSymbol = 5;
        const int SymbolMask = (1 << BitsPerSymbol) - 1;
        const int LowerOctetCount = 3;
        const int AddressBitCount = LowerOctetCount * 8;

        // Words in the name or description of virtual network adapters, which have private addresses too
        // but don't lead to the other players (WSL, Hyper-V, VirtualBox, VMware, Docker...).
        static readonly string[] VirtualAdapterWords = { "wsl", "vethernet", "hyper-v", "virtual", "vmware", "vbox", "docker" };

        // The address other players on the same network can reach this computer at.
        public static string LocalAddress()
        {
            // The adapter Windows would use to reach the outside: always the real Wi-Fi or Ethernet one.
            string routedAddress = DefaultRouteAddress();
            if (routedAddress != null)
            {
                return routedAddress;
            }

            // No way out (a local network without a router): pick the most likely real adapter.
            string bestAddress = null;
            int bestScore = int.MinValue;
            string publicFallback = null;
            foreach (NetworkInterface networkInterface in NetworkInterface.GetAllNetworkInterfaces())
            {
                if (networkInterface.OperationalStatus != OperationalStatus.Up
                    || networkInterface.NetworkInterfaceType == NetworkInterfaceType.Loopback)
                {
                    continue;
                }

                IPInterfaceProperties properties = networkInterface.GetIPProperties();
                int score = AdapterScore(networkInterface, properties);
                foreach (UnicastIPAddressInformation addressInformation in properties.UnicastAddresses)
                {
                    IPAddress address = addressInformation.Address;
                    if (address.AddressFamily != AddressFamily.InterNetwork)
                    {
                        continue;
                    }

                    byte[] octets = address.GetAddressBytes();
                    if (IsPrivate(octets))
                    {
                        if (score > bestScore)
                        {
                            bestScore = score;
                            bestAddress = address.ToString();
                        }
                    }
                    else if (publicFallback == null && !IsLinkLocal(octets))
                    {
                        publicFallback = address.ToString();
                    }
                }
            }

            return bestAddress ?? publicFallback ?? FallbackAddress;
        }

        // The local address of the route to the internet. A UDP "connect" sends nothing: it only asks the
        // system which adapter it would use. Null without a route, or if that address isn't a private one.
        static string DefaultRouteAddress()
        {
            try
            {
                using (var socket = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp))
                {
                    socket.Connect(new IPEndPoint(IPAddress.Parse("8.8.8.8"), 53));
                    if (socket.LocalEndPoint is IPEndPoint localEndPoint && IsPrivate(localEndPoint.Address.GetAddressBytes()))
                    {
                        return localEndPoint.Address.ToString();
                    }
                }
            }
            catch (SocketException)
            {
                // No network route: fall back to looking at the adapters.
            }

            return null;
        }

        // Higher for adapters that look like the real network: a gateway, Wi-Fi or Ethernet, not virtual.
        static int AdapterScore(NetworkInterface networkInterface, IPInterfaceProperties properties)
        {
            int score = 0;

            string label = (networkInterface.Name + " " + networkInterface.Description).ToLowerInvariant();
            foreach (string word in VirtualAdapterWords)
            {
                if (label.Contains(word))
                {
                    score -= 100;
                    break;
                }
            }

            foreach (GatewayIPAddressInformation gateway in properties.GatewayAddresses)
            {
                if (gateway.Address.AddressFamily == AddressFamily.InterNetwork && !gateway.Address.Equals(IPAddress.Any))
                {
                    score += 50;
                    break;
                }
            }

            if (networkInterface.NetworkInterfaceType == NetworkInterfaceType.Wireless80211
                || networkInterface.NetworkInterfaceType == NetworkInterfaceType.Ethernet)
            {
                score += 10;
            }

            return score;
        }

        public static string Encode(string hostAddress)
        {
            byte[] octets = IPAddress.Parse(hostAddress).GetAddressBytes();
            int packedAddress = (octets[1] << 16) | (octets[2] << 8) | octets[3];
            char[] symbols = new char[Length];
            for (int symbolIndex = Length - 1; symbolIndex >= 0; symbolIndex--)
            {
                symbols[symbolIndex] = Alphabet[packedAddress & SymbolMask];
                packedAddress >>= BitsPerSymbol;
            }

            return new string(symbols);
        }

        public static bool TryDecode(string code, string localAddress, out string hostAddress)
        {
            hostAddress = null;
            if (code == null || code.Length != Length)
            {
                return false;
            }

            if (!IPAddress.TryParse(localAddress, out IPAddress parsedLocalAddress)
                || parsedLocalAddress.AddressFamily != AddressFamily.InterNetwork)
            {
                return false;
            }

            int packedAddress = 0;
            foreach (char symbol in code)
            {
                int symbolValue = Alphabet.IndexOf(char.ToUpperInvariant(symbol));
                if (symbolValue < 0)
                {
                    return false;
                }

                packedAddress = (packedAddress << BitsPerSymbol) | symbolValue;
            }

            if (packedAddress >> AddressBitCount != 0)
            {
                return false;
            }

            byte firstOctet = parsedLocalAddress.GetAddressBytes()[0];
            hostAddress = $"{firstOctet}.{(packedAddress >> 16) & 255}.{(packedAddress >> 8) & 255}.{packedAddress & 255}";
            return true;
        }

        public static bool IsValidSymbol(char symbol)
        {
            return Alphabet.IndexOf(char.ToUpperInvariant(symbol)) >= 0;
        }

        static bool IsPrivate(byte[] octets)
        {
            return octets[0] == 10
                || (octets[0] == 192 && octets[1] == 168)
                || (octets[0] == 172 && octets[1] >= 16 && octets[1] <= 31);
        }

        static bool IsLinkLocal(byte[] octets)
        {
            return octets[0] == 169 && octets[1] == 254;
        }
    }
}
