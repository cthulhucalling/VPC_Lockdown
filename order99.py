#!/usr/bin/python

import boto3
import sys
import json
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--profile",required = True)
parser.add_argument("--region", required = True)
args = parser.parse_args()

session = boto3.Session(profile_name = args.profile)
ddb = session.resource("dynamodb", region_name = args.region)
table = ddb.Table("vpc_lockdown")
response = table.scan()

def getvpclist():
	vpcs = set(vpcid["vpcId"] for vpcid in response["Items"])
	vpclist=list(vpcs)
	return vpclist

def getlockeddownsubnets(vpcId):
	client = session.client('ec2', region_name = args.region)
	print("\t%s" %(vpcId))
	for item in response["Items"]:
		if item["vpcId"] == vpcId:
			subnet = client.describe_subnets(
				Filters = [
					{
						'Name' : 'subnet-id',
						'Values' : [item['subnetId']]
					}
				]
			)
			#print(subnet)
			for s in subnet["Subnets"]:
				print("\t\tSubnetId: %s CIDR: %s AvailabilityZone: %s" %(s["SubnetId"],s["CidrBlock"],s["AvailabilityZoneId"]))

def getunlockrequest():
	print("Unlock: All, Vpc, or Subnet?")
	response = input()
	if response == "All":
		unlockall()

def unlockall():
	client = session.client('ec2',region_name = args.region)
	nacl = client.describe_network_acls(NetworkAclIds=[],Filters=[])
	#print(json.dumps(nacl,indent=3))
	for networkacl in nacl["NetworkAcls"]:
		if len(networkacl["Associations"]) > 0:
			for i in range(len(networkacl["Associations"])):
				#get original NACL ID
				for item in response["Items"]:
					if item["subnetId"] == networkacl["Associations"][i]["SubnetId"]:
						print("Reassociating %s with original NACL" %(item["subnetId"]))
						try:
							client.replace_network_acl_association(
							NetworkAclId = item["networkAclId"],
							AssociationId = networkacl["Associations"][i]["NetworkAclAssociationId"]
							)
							#Delete entry from DynamoDB
							delete_entry = table.delete_item(
								Key = {
									'subnetId' : item["subnetId"]
								}
							)

						except Exception as e:
							print(e)

def main():
	print("VPCs in lockdown:")
	vpclist=getvpclist()
	for vpcId in vpclist:
		getlockeddownsubnets(vpcId)
	response = getunlockrequest()

if __name__ == "__main__":
	main()
