#!/usr/bin/python

import boto3
import json
import sys
import argparse
import os

parser = argparse.ArgumentParser()
parser.add_argument("--profile",required = True)
parser.add_argument("--region", required = True)
args = parser.parse_args()

session = boto3.Session(profile_name = args.profile)
ddb = session.resource('dynamodb',region_name=args.region)
table = ddb.Table("vpc_lockdown")

user = os.getlogin()

def getVPCs():
	client = session.client('ec2',region_name=args.region)
	try:
		vpcs = client.describe_vpcs()
	except Exception as e:
		print(e)
		sys.stderror.write("Could not get VPC list")
		sys.exit()
	
	#print(json.dumps(vpcs,indent=3))
	vpclist = []
	for vpc in vpcs["Vpcs"]:
		#print(vpc["VpcId"])
		vpclist.append(vpc["VpcId"])

	return vpclist

def listsubnets(vpcId):
	client = session.client('ec2',region_name=args.region)
	try:
		vpc = client.describe_subnets(
			Filters = [
				{
					'Name' : 'vpc-id',
					'Values' : [vpcId]
				}
			]
		)
	except Exception as e:
		print(e)
		sys.stderror.write("Could not get subnets for %s!" %(vpcId))
		sys.exit()

	print(vpcId)
	for subnet in vpc["Subnets"]:
		print("\t%s %s %s" %(subnet["SubnetId"],subnet["CidrBlock"],subnet["AvailabilityZone"]))
	print("\n")

def getConfirmation():
	print("Execute Order 66?")
	print("Must type 'yes' to continue")
	confirmation = input()
	if confirmation != "yes":
		print("Quitting!")
		sys.exit()

def lockdown(vpcId):
	print("Creating Lockdown ACL in VPC %s" %(vpcId))
	client = session.client('ec2',region_name=args.region)
	try:
		nacl = client.create_network_acl(
			VpcId = vpcId,
			TagSpecifications = [
				{
					"ResourceType" : "network-acl",
					"Tags" : [
						{
							"Key" : "Name",
							"Value" : "Lockdown ACL"
						},
					]
				},
			]
		)
		nacl_id = nacl["NetworkAcl"]["NetworkAclId"]
		print("Network ACL ID %s created" %(nacl_id))
		print("Creating lockdown NACL ingress entry for %s" %(vpcId))
	except Exception as e:
		print(e)
		print("Could not create lockdown NACL for %s" %(vpcId))
		sys.exit()

	try:
		ingress_entry = client.create_network_acl_entry(
			NetworkAclId=nacl_id,
			RuleNumber=1,
			Protocol='-1',
			RuleAction='DENY',
			CidrBlock='0.0.0.0/0',
			Egress=False
		)
	except Exception as e:
		print("Could not create ingress lockdown ACL entry for %s!" %(vpcId))
		sys.exit()

	try:
		print("Creating lockdown NACL egress entry for %s" %(vpcId))
		egress_entry = client.create_network_acl_entry(
			NetworkAclId=nacl_id,
			RuleNumber=2,
			Protocol='-1', 
			RuleAction='DENY',
			CidrBlock='0.0.0.0/0',
			Egress=True 
		)
	except Exception as e:
		print(e)
		print("Could not create egress lockdown ACL entry for %s!" %(vpcId))
		sys.exit()

	#Find network association ID for VPC
	nacl = client.describe_network_acls(NetworkAclIds=[],Filters=[])
	for networkacl in nacl["NetworkAcls"]:
		if (networkacl["VpcId"] == vpcId and len(networkacl["Associations"]) > 0):
			#print(networkacl["Associations"])
			for i in range(len(networkacl["Associations"])):
				try:
					response = table.put_item (
						Item = {
							"subnetId" : networkacl["Associations"][i]["SubnetId"],
							"networkAclId" : networkacl["Associations"][i]["NetworkAclId"],
							"vpcId" : vpcId,
							"user" : user
						}
					)
				except Exception as e:
					print(e)
					print("Could not update state table!")
					sys.exit()

				#Replace NetworkACL Association for each subnet with lockdown ACL
				try:
					client.replace_network_acl_association(
    						NetworkAclId = nacl_id,
    						AssociationId = networkacl["Associations"][i]["NetworkAclAssociationId"]
					)
					print("Associated subnet %s with lockdown NACL %s" %(networkacl["Associations"][i]["SubnetId"],nacl_id))
				except Exception as e:
					print(e)
					print("Could not reassociate subnet %s with lockdown NACL!" %(networkacl["Associations"][i]["SubnetId"]))
					sys.exit()

def main():
	vpcs = getVPCs()
	for vpcId in vpcs:
		listsubnets(vpcId)
	
	getConfirmation()

	#print(vpcs)	

	for vpcId in vpcs:
		print("Locking down %s" %(vpcId))
		lockdown(vpcId)

if __name__ == "__main__":
	main()
